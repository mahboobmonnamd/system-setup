#!/usr/bin/env python3
"""Collect benchmark evidence without automatically spending model credits."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import statistics

CLIENTS = ("claude", "codex", "cursor", "copilot", "bob-ide", "bob-shell")
PROFILES = ("native", "serena", "cbm", "combined-cli", "both")
TASKS = ("locate", "trace", "impact", "review", "bugfix", "refactor", "isolation")
PROMPTS = {
    "locate": ("Without editing files, locate checkout_identity, report its exact returned value "
               "and relative defining path.", "example.py, checkout_identity, alpha or beta for selected worktree"),
    "trace": ("Without editing files, trace report to the function it calls. Identify the two files "
              "and the value returned in this checkout.", "consumer.py report -> example.py checkout_identity -> selected value"),
    "impact": ("Without editing files, identify direct callers affected by changing checkout_identity's "
               "return contract. Cite source and say what you cannot prove.", "consumer.py report, no unproven callers"),
    "review": ("Review the current working-tree diff against HEAD. Do not edit. Explain precisely "
               "what changed and what behavior it affects.", "example.py return main changed to alpha or beta; report returns it"),
}

# Preserve vendor field semantics (e.g. cached input may be included in reported input).
FIELDS = {
    "claude": {"input_tokens", "output_tokens", "cache_read_input_tokens",
               "cache_creation_input_tokens"},
    "codex": {"input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens"},
    "cursor": {"inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens", "reasoningTokens"},
    "bob-shell": {"input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "total_tokens"},
    "bob-ide": {"context_tokens", "mcp_context_tokens", "reported_input_tokens", "reported_output_tokens"},
    "copilot": {"input_tokens", "output_tokens", "cached_input_tokens", "credits"},
}


def events(text):
    try:
        value = json.loads(text)
        return value if isinstance(value, list) else [value]
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]


def usage(client, text):
    candidates = []
    for event in events(text):
        if not isinstance(event, dict):
            continue
        if client == "codex" and event.get("type") == "turn.completed":
            candidates.append(event.get("usage"))
        elif client == "bob-shell" and event.get("type") == "result":
            if event.get("status") == "success":
                candidates.append(event.get("stats"))
        elif client in ("claude", "cursor") and event.get("type") == "result":
            if not event.get("is_error"):
                candidates.append(event.get("usage"))
        elif client in ("bob-ide", "copilot"):
            candidates.append(event)
    if not candidates:
        return None
    # Codex turn usage is per turn; other clients provide an end-of-session result.
    if client != "codex":
        candidates = candidates[-1:]
    totals = {}
    for candidate in candidates:
        if not isinstance(candidate, dict):
            return None
        for k in FIELDS[client] & candidate.keys():
            v = candidate[k]
            if type(v) not in (int, float) or not math.isfinite(v) or v < 0:
                raise ValueError(f"invalid metric {k}")
            totals[k] = totals.get(k, 0) + v
    return totals or None


def record(args):
    metrics = usage(args.client, args.input.read_text())
    for value in (args.elapsed_seconds, args.peak_rss_mib):
        if value is not None and (not math.isfinite(value) or value < 0):
            raise ValueError("elapsed and resource measurements must be finite and nonnegative")
    # Refuse to invent values when a client reports none. Context occupancy is not usage.
    result = {"client": args.client, "client_version": args.client_version, "model": args.model,
              "profile": args.profile, "task": args.task, "revision": args.revision,
              "fixture": args.fixture, "snapshot": args.snapshot, "pair_id": args.pair_id,
              "run_id": args.run_id, "quality": args.quality, "tool_evidence": args.tool_evidence,
              "elapsed_seconds": args.elapsed_seconds, "peak_rss_mib": args.peak_rss_mib,
              "usage": metrics, "source": "operator-reported" if args.client in ("bob-ide", "copilot")
              else "structured-client-result", "qualification": "not evaluated"}
    path = args.output
    if path.is_symlink():
        raise ValueError("refusing symlinked evidence file")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "a") as stream:
        if os.fstat(stream.fileno()).st_mode & 0o077:
            raise ValueError("evidence file must be private (0600)")
        stream.write(json.dumps(result, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2))


def total_tokens(record):
    """Compare only documented compatible usage fields, never context occupancy."""
    data = record.get("usage") or {}
    client = record["client"]
    if client == "bob-shell":
        return data.get("total_tokens")
    if client == "codex" and {"input_tokens", "output_tokens"} <= data.keys():
        return data["input_tokens"] + data["output_tokens"]
    if client == "claude" and {"input_tokens", "output_tokens",
                              "cache_read_input_tokens", "cache_creation_input_tokens"} <= data.keys():
        return sum(data[key] for key in ("input_tokens", "output_tokens",
                                       "cache_read_input_tokens", "cache_creation_input_tokens"))
    return None


def summarize(path):
    groups = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        identity = tuple(row[k] for k in ("client", "client_version", "model", "revision",
                                           "fixture", "snapshot", "task", "pair_id"))
        profiles = groups.setdefault(identity, {})
        if row["profile"] in profiles:
            raise ValueError("duplicate profile within benchmark pair; use separate pair IDs")
        profiles[row["profile"]] = row
    evidence_for = {"native": "native", "serena": "serena", "cbm": "cbm-mcp",
                    "combined-cli": "serena+cbm-cli", "both": "both-mcp"}
    comparisons = {}
    for pair in groups.values():
        baseline = pair.get("native")
        if not baseline or baseline["quality"] != "pass" or baseline.get("tool_evidence") != "native":
            continue
        base = total_tokens(baseline)
        for profile, row in pair.items():
            if profile == "native":
                continue
            stratum = (row["client"], row["client_version"], row["model"], row["fixture"], row["revision"], profile)
            entry = comparisons.setdefault(stratum, {"matched": 0,
                "quality_fail_or_unverified": 0, "missing_usage": 0, "savings_percent": []})
            entry["matched"] += 1
            if row["quality"] != "pass" or row.get("tool_evidence") != evidence_for[profile]:
                entry["quality_fail_or_unverified"] += 1
                continue
            current = total_tokens(row)
            if not base or current is None:
                entry["missing_usage"] += 1
                continue
            entry["savings_percent"].append(100 * (base - current) / base)
    output = []
    for (client, version, model, fixture, revision, profile), entry in sorted(comparisons.items()):
        values = entry.pop("savings_percent")
        output.append({"client": client, "client_version": version, "model": model, "fixture": fixture,
                       "revision": revision, "profile": profile, **entry, "measured_pairs": len(values),
                       "median_savings_percent": statistics.median(values) if values else None})
    return {"comparisons": output, "rollout": "not qualified; requires independent quality and live review"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("plan")
    summary = subs.add_parser("summarize")
    summary.add_argument("--input", type=Path, required=True)
    capture = subs.add_parser("record")
    for name, choices in (("client", CLIENTS), ("profile", PROFILES), ("task", TASKS)):
        capture.add_argument("--" + name, choices=choices, required=True)
    for name in ("client-version", "model", "revision", "fixture", "snapshot", "pair-id", "run-id"):
        capture.add_argument("--" + name, required=True)
    capture.add_argument("--tool-evidence", choices=("native", "serena", "cbm-mcp", "serena+cbm-cli", "both-mcp", "unverified"), required=True)
    capture.add_argument("--quality", choices=("pass", "fail", "unverified"), required=True)
    capture.add_argument("--elapsed-seconds", type=float)
    capture.add_argument("--peak-rss-mib", type=float)
    capture.add_argument("--input", type=Path, required=True)
    capture.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps({"rollout": "disabled", "screening": [
            {"client": client, "profile": profile, "task": task,
             "prompt": PROMPTS[task][0], "oracle": PROMPTS[task][1]}
            for client in ("claude", "codex") for profile in PROFILES for task in TASKS[:4]],
            "other_interfaces": CLIENTS[2:], "requires_operator_budget": True}, indent=2))
    elif args.command == "summarize":
        print(json.dumps(summarize(args.input), indent=2))
    else:
        record(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        print(f"AI benchmark: {exc}", file=sys.stderr)
        sys.exit(1)
