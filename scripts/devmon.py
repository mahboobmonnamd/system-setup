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
import stat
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
MAX_TIME = 4102444800  # year 2100: later values are not timestamps and cannot be displayed
CLOCK_SLACK = 5 * 60  # an observation dated further ahead than this is not believed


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

def statusline_record(payload, state, now):
    """Keep the subscription limits Claude Code passes to its status line command.

    observed_at moves only when the session has had a new API response, so a redraw
    of an idle session cannot make old numbers look fresh.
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
    api_ms = number(mapping(payload.get("cost")).get("total_api_duration_ms"))
    numbers = {name: [value["used_percent"], value["resets_at"]] for name, value in windows.items()}
    if previous:
        if api_ms is not None and previous.get("api_ms") == api_ms:
            return windows
        if api_ms is None and previous.get("numbers") == numbers:
            return windows
    write_json(target, {"api_ms": api_ms, "numbers": numbers, "windows": windows})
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


def write_json(path, value):
    handle, temporary = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as output:
            json.dump(value, output)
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
    """Providers with something observed on this machine; unused ones are omitted."""
    paths = paths or locations()
    now = time.time() if now is None else now
    since = midnight(now) if since is None else since
    cache = cache or LineCache()
    found = []
    for name in PROVIDERS:
        if name == "claude":
            limits, tokens = claude_limits(paths["state"], now), claude_tokens(paths["claude"], since, cache)
            used = (paths["claude"] / "projects", "*.jsonl")
        else:
            limits, tokens = codex_limits(paths["codex"], now), codex_tokens(paths["codex"], since, cache)
            used = (paths["codex"] / "sessions", "rollout-*.jsonl")
        if tokens or any(limits.values()) or recent_files(used[0], used[1], now - KEEP_OBSERVATIONS):
            found.append({"id": name, "limits": limits, "tokens_today": tokens})
    return found


def document(kind, found, now, **extra):
    return {"schema": SCHEMA, "kind": kind, "generated_at": int(now), "providers": found, **extra}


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    line = commands.add_parser("statusline", help="record limits from Claude Code's status line input")
    line.add_argument("--quiet", action="store_true", help="record only; print nothing")
    commands.add_parser("usage", help="print this machine's provider usage as JSON")
    args = parser.parse_args(argv)
    if args.action == "statusline":
        return statusline(args)
    now = time.time()
    json.dump(document("native", providers(now=now), now), sys.stdout)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
