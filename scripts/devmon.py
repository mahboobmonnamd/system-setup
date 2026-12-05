#!/usr/bin/env python3
"""Local Claude Code and Codex usage, in the metrics format shared by the monitors.

Reads only usage numbers. It never opens authentication files and never contacts a
provider. Subscription limits are reported only as the provider's own tool recorded
them; token counts are what this machine observed and say nothing about a quota.

Runs on the guest and on the Mac, so it stays compatible with Python 3.9.
"""

import argparse
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time


SCHEMA = 1
PROVIDERS = ("claude", "codex")
WINDOWS = {"five_hour": 300, "weekly": 7 * 24 * 60}  # minutes
TOKEN_FIELDS = ("input", "output", "cache_read", "cache_write")
STALE_AFTER = 30 * 60
KEEP_OBSERVATIONS = 8 * 86400  # longer than the weekly window
TAIL_BYTES = 512 * 1024
STATUSLINE_INPUT_LIMIT = 1 << 20
MAX_NUMBER = 1 << 62
MAX_TOKENS = 10 ** 15  # far beyond a day of use; sums stay exact in every reader
MAX_TIME = 4102444800  # year 2100: later values are not timestamps and cannot be displayed
CLOCK_SLACK = 5 * 60  # an observation dated further ahead than this is not believed
GUEST_OUTPUT_LIMIT = 64 * 1024
GUEST_TIMEOUT = 45
GUEST_STATUSES = ("ok", "not_configured", "not_created", "stopped", "needs_provisioning", "unavailable")
VM_FIELDS = ("cpus", "memory_used", "memory_total", "disk_used", "disk_total")
WORKSPACE_FIELDS = ("projects", "tasks", "active", "containers")
TASK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")  # TASK_ID in workspace.py
TASK_FIELDS = ("memory", "memory_limit", "processes", "duration")
TASK_LIMIT = 20
ALERT_THRESHOLDS = (20, 5)  # percent remaining
SAME_WINDOW = 15 * 60  # reported reset times of one window may differ slightly


def number(value, maximum=MAX_NUMBER):
    """A finite non-negative number, or None. Booleans are not numbers here."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    # Compare before isfinite, which overflows on huge integers.
    if value < 0 or value > maximum or (isinstance(value, float) and not math.isfinite(value)):
        return None
    return value


def count(value):
    value = number(value)
    return None if value is None else int(value)


def mapping(value):
    return value if isinstance(value, dict) else {}


def parse_time(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.timestamp() if parsed.tzinfo else None


def midnight(now):
    local = datetime.datetime.fromtimestamp(now)
    return int(local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def window(used, resets_at, observed_at):
    used = number(used, 100000)
    resets_at, observed_at = (None if number(at, MAX_TIME) is None else int(at) for at in (resets_at, observed_at))
    if used is None or resets_at is None or observed_at is None:
        return None
    return {"used_percent": float(used), "resets_at": resets_at, "observed_at": observed_at}


def window_state(value, now):
    """'expired' means the window reset after the last observation: the remainder is unknown."""
    if value is None:
        return "unavailable"
    if value["resets_at"] <= now:
        return "expired"
    return "stale" if now - value["observed_at"] > STALE_AFTER else "fresh"


def remaining_percent(value):
    return max(0.0, 100.0 - value["used_percent"])


def locations(home=None, env=None):
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    return {
        "claude": Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude"),
        "codex": Path(env.get("CODEX_HOME") or home / ".codex"),
        # Not under XDG_CACHE_HOME or XDG_STATE_HOME: a leased run redirects caches,
        # and every session of this account must write to one place.
        "state": home / ".local/state/devmon",
    }


def open_regular(path):
    """Open for reading without ever blocking on a pipe left where a file is expected."""
    handle = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise OSError(f"Not a regular file: {path}")
        return os.fdopen(handle, "rb")
    except BaseException:
        os.close(handle)
        raise


def recent_files(base, pattern, since):
    """(path, mtime) of matching regular files changed since a time, newest first."""
    found = []
    try:
        for path in base.rglob(pattern):
            try:
                info = path.stat()
            except OSError:
                continue
            if info.st_mtime >= since and path.is_file():
                found.append((path, info.st_mtime))
    except OSError:
        pass
    return sorted(found, key=lambda item: item[1], reverse=True)


class LineCache:
    """Reads each growing JSON Lines file once per process, from where it stopped."""

    def __init__(self):
        self.files = {}

    def read(self, path, needle, consume, factory):
        try:
            with open_regular(path) as stream:
                info = os.fstat(stream.fileno())
                entry = self.files.get(path)
                if entry is None or entry["inode"] != info.st_ino or info.st_size < entry["offset"]:
                    entry = self.files[path] = {"inode": info.st_ino, "offset": 0, "data": factory()}
                stream.seek(entry["offset"])
                for line in stream:
                    if not line.endswith(b"\n"):
                        break  # still being written
                    entry["offset"] += len(line)
                    if needle not in line:
                        continue
                    try:
                        value = json.loads(line)
                    except (ValueError, RecursionError):
                        continue
                    if isinstance(value, dict):
                        consume(entry["data"], value)
        except OSError:
            return None
        return entry["data"]


# --- Claude Code -----------------------------------------------------------

def last_response_time(transcript, now):
    """When the session last had a reply, from its transcript's timestamps; None if unknown."""
    if not isinstance(transcript, str) or not transcript:
        return None
    for line in reversed(tail_lines(transcript)):
        if b'"assistant"' not in line:
            continue
        try:
            value = mapping(json.loads(line))
        except (ValueError, RecursionError):
            continue
        at = parse_time(value.get("timestamp")) if value.get("type") == "assistant" else None
        if at is not None:
            return min(int(at), int(now))
    return None


def reply_out_of_reach(transcript):
    try:
        return os.path.getsize(transcript) > TAIL_BYTES
    except (OSError, TypeError, ValueError):
        return False


def statusline_record(payload, state, now):
    """Keep the subscription limits Claude Code passes to its status line command.

    observed_at moves only when the session has had a new API response, so a redraw
    of an idle session cannot make old numbers look fresh. A session seen for the
    first time may have been idle for hours, so its numbers are dated by its last reply.
    """
    limits = mapping(payload.get("rate_limits"))
    windows = {}
    for name, source in (("five_hour", "five_hour"), ("weekly", "seven_day")):
        raw = mapping(limits.get(source))
        value = window(raw.get("used_percentage"), raw.get("resets_at"), now)
        if value:
            windows[name] = value
    session = payload.get("session_id")
    if not windows or not isinstance(session, str):
        return windows
    directory = state / "claude"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = directory / (hashlib.sha256(session.encode("utf-8", "replace")).hexdigest()[:24] + ".json")
    previous = load_json(target)
    stored = windows
    api_ms = number(mapping(payload.get("cost")).get("total_api_duration_ms"))
    numbers = {name: [value["used_percent"], value["resets_at"]] for name, value in windows.items()}
    if previous:
        if api_ms is not None and previous.get("api_ms") == api_ms:
            return windows
        if api_ms is None and previous.get("numbers") == numbers:
            return windows
    else:
        replied = last_response_time(payload.get("transcript_path"), now)
        if replied is not None:
            for value in windows.values():
                value["observed_at"] = replied
        elif reply_out_of_reach(payload.get("transcript_path")):
            stored = {}  # age unknown: wait for the session's next reply
    write_json(target, {"api_ms": api_ms, "numbers": numbers, "windows": stored})
    for other in directory.glob("*.json"):
        try:
            if now - other.stat().st_mtime > KEEP_OBSERVATIONS:
                other.unlink()
        except OSError:
            pass
    return windows


def load_json(path):
    try:
        with open_regular(path) as stream:
            return mapping(json.loads(stream.read(STATUSLINE_INPUT_LIMIT)))
    except (OSError, ValueError, RecursionError):
        return {}


def write_json(path, value, mode=None, indent=None):
    handle, temporary = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as output:
            json.dump(value, output, indent=indent, allow_nan=False, ensure_ascii=not indent)
            if indent:
                output.write("\n")
        if mode is not None:
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def newest(current, candidate):
    if candidate and (current is None or candidate["observed_at"] > current["observed_at"]):
        return candidate
    return current


def believable(value, now):
    return value if value and value["observed_at"] <= now + CLOCK_SLACK else None


def claude_limits(state, now=None):
    now = time.time() if now is None else now
    result = {name: None for name in WINDOWS}
    try:
        paths = list((state / "claude").glob("*.json"))
    except OSError:
        paths = []
    for path in paths:
        windows = mapping(load_json(path).get("windows"))
        for name in WINDOWS:
            raw = mapping(windows.get(name))
            result[name] = newest(result[name], believable(window(
                raw.get("used_percent"), raw.get("resets_at"), raw.get("observed_at")), now))
    return result


def claude_message(messages, value):
    if value.get("type") != "assistant":
        return
    message = mapping(value.get("message"))
    usage = mapping(message.get("usage"))
    at = parse_time(value.get("timestamp"))
    key = message.get("id") or value.get("uuid")
    if not usage or at is None or not isinstance(key, str):
        return
    tokens = tuple(count(usage.get(name)) or 0 for name in (
        "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    key = (key, str(value.get("requestId")))
    # One response is written once per content block, with growing counts.
    previous = messages.get(key)
    if previous:
        tokens = tuple(map(max, tokens, previous[1]))
        at = min(at, previous[0])
    messages[key] = (at, tokens)


def claude_tokens(config, since, cache):
    messages = {}
    for path, _ in recent_files(config / "projects", "*.jsonl", since):
        found = cache.read(path, b'"usage"', claude_message, dict)
        # Resumed sessions copy history into new files; the message ID removes repeats.
        for key, (at, tokens) in (found or {}).items():
            previous = messages.get(key)
            messages[key] = (at, tuple(map(max, tokens, previous[1]))) if previous else (at, tokens)
    today = [(at, tokens) for at, tokens in messages.values() if at >= since]
    return token_report(today, since)


def token_report(entries, since, now=None):
    now = time.time() if now is None else now
    entries = [entry for entry in entries if entry[0] <= now + CLOCK_SLACK]
    if not entries:
        return None
    totals = {name: sum(tokens[index] for _, tokens in entries) for index, name in enumerate(TOKEN_FIELDS)}
    if any(amount > MAX_TOKENS for amount in totals.values()):
        return None
    totals["observed_at"] = int(max(at for at, _ in entries))
    totals["since"] = int(since)
    return totals


# --- Codex -----------------------------------------------------------------

def codex_payload(value):
    payload = mapping(value.get("payload"))
    if value.get("type") != "event_msg" or payload.get("type") != "token_count":
        return None
    return payload


def codex_windows(value):
    """The windows in one rollout line, matched by duration rather than position."""
    payload = codex_payload(value)
    at = parse_time(value.get("timestamp"))
    if payload is None or at is None:
        return {}
    limits = mapping(payload.get("rate_limits"))
    if limits.get("limit_id") not in (None, "codex"):
        return {}  # a model-specific allowance, not the plan's
    found = {}
    for slot in ("primary", "secondary"):
        raw = mapping(limits.get(slot))
        minutes = number(raw.get("window_minutes"))
        for name, expected in WINDOWS.items():
            if minutes is not None and abs(minutes - expected) <= 1:
                value_ = window(raw.get("used_percent"), raw.get("resets_at"), at)
                if value_:
                    found[name] = value_
    return found


def tail_lines(path):
    try:
        with open_regular(path) as stream:
            size = os.fstat(stream.fileno()).st_size
            stream.seek(max(0, size - TAIL_BYTES))
            lines = stream.read(TAIL_BYTES).split(b"\n")
    except OSError:
        return []
    return lines[1:] if size > TAIL_BYTES else lines


def codex_limits(config, now):
    result = {name: None for name in WINDOWS}
    for path, modified in recent_files(config / "sessions", "rollout-*.jsonl", now - KEEP_OBSERVATIONS):
        # Files are newest first: once both windows are newer than a file, stop.
        if all(result[name] and result[name]["observed_at"] > modified for name in WINDOWS):
            break
        for line in tail_lines(path):
            if b'"rate_limits"' not in line:
                continue
            try:
                value = json.loads(line)
            except (ValueError, RecursionError):
                continue
            for name, found in codex_windows(mapping(value)).items():
                result[name] = newest(result[name], believable(found, now))
    return result


def codex_counts(raw):
    """Codex counts cached input inside input_tokens."""
    total = count(raw.get("input_tokens")) or 0
    cached = count(raw.get("cached_input_tokens")) or 0
    return (max(0, total - cached), count(raw.get("output_tokens")) or 0, cached, 0)


def codex_event(state, value):
    payload = codex_payload(value)
    at = parse_time(value.get("timestamp"))
    if payload is None or at is None:
        return
    info = mapping(payload.get("info"))
    total, last = mapping(info.get("total_token_usage")), mapping(info.get("last_token_usage"))
    if not total:
        return
    total = codex_counts(total)
    previous = state.get("total")
    # The first total of a forked or resumed file includes history, so use the last turn.
    if previous is None or any(now < before for now, before in zip(total, previous)):
        delta = codex_counts(last)
    else:
        delta = tuple(now - before for now, before in zip(total, previous))
    state["total"] = total
    if any(delta):
        state.setdefault("entries", []).append((at, delta))


def codex_tokens(config, since, cache):
    today = []
    for path, _ in recent_files(config / "sessions", "rollout-*.jsonl", since):
        state = cache.read(path, b'"token_count"', codex_event, dict)
        today += [entry for entry in (state or {}).get("entries", []) if entry[0] >= since]
    return token_report(today, since)


# --- Shared format ---------------------------------------------------------

def providers(paths=None, now=None, since=None, cache=None):
    """Providers with a limit or token reading on this machine; others are omitted."""
    paths = paths or locations()
    now = time.time() if now is None else now
    since = midnight(now) if since is None else since
    cache = cache or LineCache()
    found = []
    for name in PROVIDERS:
        if name == "claude":
            limits, tokens = claude_limits(paths["state"], now), claude_tokens(paths["claude"], since, cache)
        else:
            limits, tokens = codex_limits(paths["codex"], now), codex_tokens(paths["codex"], since, cache)
        if tokens or any(limits.values()):
            found.append({"id": name, "limits": limits, "tokens_today": tokens})
    return found


def document(kind, found, now, **extra):
    return {"schema": SCHEMA, "kind": kind, "generated_at": int(now), "providers": found, **extra}


# --- Mac side: guest totals, merging and alerts ----------------------------

def active_tasks(value):
    """Task rows, accepted only when the user asked for names."""
    rows = []
    for item in (value if isinstance(value, list) else [])[:TASK_LIMIT]:
        item = mapping(item)
        name = item.get("name")
        if isinstance(name, str) and TASK_NAME.fullmatch(name):
            rows.append({"name": name, "cpu_percent": number(item.get("cpu_percent"), 100000),
                         **{field: count(item.get(field)) for field in TASK_FIELDS}})
    return rows


def sanitize_guest(value, received_at, task_names=False):
    """Rebuild a guest report from known numeric fields; no guest text survives.

    Observation times are moved onto this machine's clock using the report's own age.
    """
    value = mapping(value)
    generated = count(value.get("generated_at"))
    if value.get("schema") != SCHEMA or value.get("kind") != "linux-vm" or generated is None:
        raise ValueError("Not a guest metrics report")
    shift = int(received_at) - generated

    def local(at):
        at = count(at)
        # Never later than receipt: the guest cannot date a reading ahead of the Mac's own.
        return None if at is None else max(0, min(int(received_at), at + shift))

    found = {}
    listed = value.get("providers")
    for item in listed if isinstance(listed, list) else []:
        item = mapping(item)
        name = item.get("id")
        if name not in PROVIDERS:
            continue
        limits = {}
        for slot in WINDOWS:
            raw = mapping(mapping(item.get("limits")).get(slot))
            limits[slot] = believable(window(
                raw.get("used_percent"), raw.get("resets_at"), local(raw.get("observed_at"))), received_at)
        raw = mapping(item.get("tokens_today"))
        tokens = {field: number(raw.get(field), MAX_TOKENS) for field in TOKEN_FIELDS}
        if any(not isinstance(amount, int) for amount in tokens.values()):
            tokens = None
        else:
            tokens.update(observed_at=local(raw.get("observed_at")), since=count(raw.get("since")))
        found[name] = {"id": name, "limits": limits, "tokens_today": tokens}
    vm = mapping(value.get("vm"))
    workspaces = mapping(value.get("workspaces"))
    extra = {"active_tasks": active_tasks(value.get("active_tasks"))} if task_names else {}
    return {
        **extra,
        "schema": SCHEMA, "kind": "linux-vm", "generated_at": int(received_at),
        "providers": [found[name] for name in PROVIDERS if name in found],
        "vm": {"cpu_percent": number(vm.get("cpu_percent"), 100),
               **{field: count(vm.get(field)) for field in VM_FIELDS}},
        "workspaces": {field: count(workspaces.get(field)) for field in WORKSPACE_FIELDS},
    }


def query_guest(devctl, since, now, task_names=False):
    """(status, report). The Mac asks; the guest cannot push anything."""
    if devctl is None:
        return "not_configured", None
    try:
        command = [sys.executable, "-I", str(devctl), "metrics", "--since", str(since)]
        if task_names:
            command.append("--task-names")
        result = subprocess.run(command,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=GUEST_TIMEOUT)
        if result.returncode or len(result.stdout) > GUEST_OUTPUT_LIMIT:
            return "unavailable", None
        reply = mapping(json.loads(result.stdout))
        status = reply.get("status")
        if status not in GUEST_STATUSES:
            return "unavailable", None
        return status, sanitize_guest(reply.get("snapshot"), now, task_names) if status == "ok" else None
    except (OSError, subprocess.TimeoutExpired, ValueError, RecursionError):
        return "unavailable", None


def merge(sources, now, since):
    """One entry per provider: the latest observation of each limit, and summed tokens.

    sources is a list of (name, providers). Limits belong to an account, so the newest
    observation wins; token counts belong to a machine, so today's are added.
    """
    merged = []
    for name in PROVIDERS:
        present = [(source, item) for source, found in sources for item in found if item["id"] == name]
        if not present:
            continue
        limits = {}
        for slot in WINDOWS:
            best, origin = None, None
            for source, item in present:
                value = item["limits"].get(slot)
                if value and newest(best, value) is value:
                    best, origin = value, source
            limits[slot] = {"state": window_state(best, now)}
            if best:
                limits[slot].update(best, source=origin, remaining_percent=remaining_percent(best))
        today = [(source, item["tokens_today"]) for source, item in present
                 if item["tokens_today"] and item["tokens_today"]["since"] == since]
        tokens = None
        if today:
            tokens = {field: sum(report[field] for _, report in today) for field in TOKEN_FIELDS}
            tokens["sources"] = [source for source, _ in today]
        merged.append({"id": name, "limits": limits, "tokens_today": tokens})
    return merged


def alerts(merged, memory):
    """Thresholds newly crossed, once per limit window. Updates memory in place."""
    due = []
    for item in merged:
        for slot, value in item["limits"].items():
            if value["state"] != "fresh":
                continue
            key = f"{item['id']}/{slot}"
            record = mapping(memory.get(key))
            previous = number(record.get("resets_at"))
            same = previous is not None and abs(value["resets_at"] - previous) <= SAME_WINDOW
            fired = record.get("fired") if same else None
            fired = list(fired) if isinstance(fired, list) else []
            crossed = [limit for limit in ALERT_THRESHOLDS
                       if value["remaining_percent"] <= limit and limit not in fired]
            if crossed:
                due.append({"provider": item["id"], "window": slot, "threshold": min(crossed),
                            "remaining_percent": value["remaining_percent"], "resets_at": value["resets_at"]})
            memory[key] = {"resets_at": value["resets_at"], "fired": fired + crossed}
    return due


def host_snapshot(devctl=None, state_file=None, now=None, paths=None, cache=None, task_names=False):
    """What the desktop widget displays. The state file holds numbers only."""
    now = int(time.time() if now is None else now)
    since = midnight(now)
    memory = load_json(state_file) if state_file else {}
    native = providers(paths=paths, now=now, since=since, cache=cache)
    status, guest = query_guest(devctl, since, now, task_names)
    if guest:
        # Task rows are shown while current and never stored.
        memory["guest"] = {key: value for key, value in guest.items() if key != "active_tasks"}
    elif status == "not_created":
        memory.pop("guest", None)  # a deleted guest has nothing left to report
    last = None
    if not guest and status != "not_configured" and memory.get("guest"):
        # Keep showing what the guest last reported, with its original observation times.
        try:
            last = sanitize_guest(memory["guest"], count(mapping(memory["guest"]).get("generated_at")) or 0)
        except ValueError:
            pass
    if last and now - last["generated_at"] > KEEP_OBSERVATIONS:
        last = None
    reported = guest or last
    sources = [("mac", native)]
    if reported:
        sources.append(("vm", reported["providers"]))
    merged = merge(sources, now, since)
    due = []
    if state_file:
        record = mapping(memory.get("alerts"))
        due = alerts(merged, record)
        memory["alerts"] = record
        state_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_json(state_file, memory)
    return {
        "schema": SCHEMA, "kind": "host", "generated_at": now, "providers": merged, "alerts": due,
        "guest": {"status": status, "vm": guest and guest["vm"], "workspaces": guest and guest["workspaces"],
                  "active_tasks": guest and guest.get("active_tasks"),
                  "last_report_at": reported and reported["generated_at"]},
    }


def format_snapshot(report):
    """Human-readable view of the same snapshot used by the Mac widget."""
    def stamp(value):
        return datetime.datetime.fromtimestamp(value).astimezone().strftime("%a %H:%M %Z")

    def gib(value):
        return "—" if value is None else f"{value / 1024**3:.1f} GiB"

    guest = report["guest"]
    lines = ["DevMonitor", f"Read at: {stamp(report['generated_at'])}", "", "AI usage"]
    if not report["providers"]:
        lines.append("  No provider observations found")
    for provider in report["providers"]:
        lines.append(f"  {provider['id'].capitalize() if provider['id'] != 'codex' else 'Codex'}")
        for slot, label in (("five_hour", "5 hours"), ("weekly", "Week")):
            limit = provider["limits"][slot]
            state = limit["state"]
            detail = state
            if state in ("fresh", "stale"):
                detail = (f"{math.floor(limit['remaining_percent'])}% left · resets {stamp(limit['resets_at'])}"
                          f" · seen {stamp(limit['observed_at'])} ({limit['source']}, {state})")
            elif state == "expired":
                detail = "unknown (reset since last observation)"
            lines.append(f"    {label:8} {detail}")
        tokens = provider["tokens_today"]
        if tokens:
            lines.append("    Tokens today: " + " · ".join(
                f"{tokens[key]:,} {key.replace('_', ' ')}" for key in TOKEN_FIELDS)
                + f" ({', '.join(tokens['sources'])})")
    status = guest["status"]
    lines.extend(["", f"Linux VM: {status.replace('_', ' ')}"])
    if status == "ok":
        vm, workspaces = guest["vm"], guest["workspaces"]
        cpu = vm.get("cpu_percent")
        lines.append("  CPU: " + ("—" if cpu is None else f"{cpu:.0f}%"))
        for title, key in (("Memory", "memory"), ("Storage", "disk")):
            lines.append(f"  {title}: {gib(vm.get(key + '_used'))} / {gib(vm.get(key + '_total'))}")
        active, containers = workspaces.get("active"), workspaces.get("containers")
        lines.append(f"  Active workspaces: {active if active is not None else '—'}"
                     f" · containers: {containers if containers is not None else '—'}")
        for task in guest.get("active_tasks") or []:
            lines.append(f"    {task['name']} · memory {gib(task.get('memory'))}")
    elif status != "not_configured":
        lines.append("  No current guest metrics; VM was not started.")
        if guest.get("last_report_at"):
            lines.append(f"  Last guest observation: {stamp(guest['last_report_at'])}")
        lines.append("  Token totals may omit current guest activity.")
    return "\n".join(lines)


def statusline(args):
    """Status line command for Claude Code. It must never break the session."""
    try:
        payload = mapping(json.loads(sys.stdin.buffer.read(STATUSLINE_INPUT_LIMIT)))
        windows = statusline_record(payload, locations()["state"], int(time.time()))
    except (OSError, ValueError, RecursionError) as error:
        print(f"devmon: {type(error).__name__}", file=sys.stderr)
        return 0
    if not args.quiet:
        labels = {"five_hour": "5h", "weekly": "week"}
        text = " · ".join(f"{labels[name]} {remaining_percent(value):.0f}% left"
                          for name, value in windows.items())
        print(text or "limits not reported")
    return 0


def finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("number out of range")
    return value


def unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("repeated key")
    return value


def reject(text):
    raise ValueError(f"{text} is not JSON")


def edit_statusline(settings, command, remove):
    if settings.is_symlink():
        return f"kept {settings}: it is a link"
    try:
        # Never blocks, even if a pipe was left where the file should be.
        with open_regular(settings) as stream:
            info = os.fstat(stream.fileno())
            text = stream.read().decode("utf-8")
    except FileNotFoundError:
        info, text = None, ""
    if info and info.st_nlink > 1:
        return f"kept {settings}: it is hard linked"
    try:
        # Refuse anything that could not be written back faithfully.
        current = json.loads(text, parse_float=finite, parse_constant=reject,
                             object_pairs_hook=unique) if text.strip() else {}
    except (ValueError, RecursionError):
        current = None
    if not isinstance(current, dict):
        return f"kept {settings}: it is not a plain JSON object"
    existing = current.get("statusLine")
    ours = mapping(existing).get("command") == command
    if remove:
        if not ours:
            return "no status line of ours to remove"
        del current["statusLine"]
        result = f"removed the status line from {settings}"
    elif ours:
        return "status line already set"
    elif existing is not None:
        return f"kept your own status line in {settings}; see the workspace guide to record limits from it"
    else:
        current["statusLine"] = {"type": "command", "command": command}
        result = f"added the status line to {settings}"
    settings.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    mode = stat.S_IMODE(info.st_mode) if info else 0o600
    write_json(settings, current, mode=mode, indent=2)
    return result


def configure_statusline(command, remove=False, once=False, paths=None):
    """Add or remove our status line in Claude Code's user settings, and nothing else.

    A status line you already have is kept, as is a settings file that cannot be safely
    rewritten. With once, the offer is made a single time, whatever came of it.
    """
    paths = paths or locations()
    marker = paths["state"] / "statusline-configured"
    if once and marker.exists():
        return "already offered once; left as it is"
    result = edit_statusline(paths["claude"] / "settings.json", command, remove)
    if once:
        marker.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        marker.touch()
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    line = commands.add_parser("statusline", help="record limits from Claude Code's status line input")
    line.add_argument("--quiet", action="store_true", help="record only; print nothing")
    commands.add_parser("usage", help="print this machine's provider usage as JSON")
    combined = commands.add_parser("snapshot", help="print this Mac's usage combined with guest totals")
    combined.add_argument("--devctl", type=Path, help="system-setup's scripts/devctl; omit to skip the guest")
    combined.add_argument("--text", action="store_true", help="show a readable terminal report instead of JSON")
    combined.add_argument("--state", type=Path, help="remember the last guest report and sent alerts here")
    setup = commands.add_parser("configure-statusline",
                                help="add our status line to Claude Code's settings if it has none")
    which = setup.add_mutually_exclusive_group(required=True)
    which.add_argument("--command", dest="line", help="the status line command")
    which.add_argument("--script", type=Path, help="run this copy of devmon.py with macOS's Python")
    change = setup.add_mutually_exclusive_group()
    change.add_argument("--remove", action="store_true", help="remove it, if it is still ours")
    change.add_argument("--once", action="store_true", help="never add it again after the first time")
    combined.add_argument("--task-names", action="store_true", help="also list active VM tasks by name")
    args = parser.parse_args(argv)
    if args.action == "configure-statusline":
        line = args.line or f"/usr/bin/python3 -I {shlex.quote(str(args.script.absolute()))} statusline"
        try:
            print(configure_statusline(line, remove=args.remove, once=args.once))
        except (OSError, UnicodeError) as error:
            print(f"devmon: could not change the Claude Code settings: {error}", file=sys.stderr)
            return 1
        return 0
    if args.action == "statusline":
        return statusline(args)
    if args.action == "snapshot":
        report = host_snapshot(devctl=args.devctl, state_file=args.state, task_names=args.task_names)
        if args.text:
            print(format_snapshot(report))
        else:
            json.dump(report, sys.stdout, allow_nan=False)
            print()
        return 0
    now = time.time()
    json.dump(document("native", providers(now=now), now), sys.stdout)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
