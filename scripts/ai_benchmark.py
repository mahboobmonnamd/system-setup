#!/usr/bin/env python3
"""Collect benchmark evidence without automatically spending model credits."""
import argparse
import json
import math
import os
from pathlib import Path
import sys

CLIENTS = ("claude", "codex", "cursor", "copilot", "bob-ide", "bob-shell")
PROFILES = ("native", "serena", "cbm", "combined-cli", "both")
TASKS = ("locate", "trace", "impact", "review", "bugfix", "refactor", "isolation")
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
    # Refuse to invent values when a client reports none. Context occupancy is not usage.
    result = {"client": args.client, "client_version": args.client_version, "model": args.model,
              "profile": args.profile, "task": args.task, "revision": args.revision,
              "fixture": args.fixture, "run_id": args.run_id, "quality": args.quality,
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("plan")
    capture = subs.add_parser("record")
    for name, choices in (("client", CLIENTS), ("profile", PROFILES), ("task", TASKS)):
        capture.add_argument("--" + name, choices=choices, required=True)
    for name in ("client-version", "model", "revision", "fixture", "run-id"):
        capture.add_argument("--" + name, required=True)
    capture.add_argument("--quality", choices=("pass", "fail", "unverified"), required=True)
    capture.add_argument("--elapsed-seconds", type=float)
    capture.add_argument("--peak-rss-mib", type=float)
    capture.add_argument("--input", type=Path, required=True)
    capture.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps({"rollout": "disabled", "screening": [
            {"client": client, "profile": profile, "task": task}
            for client in ("claude", "codex") for profile in PROFILES for task in TASKS[:4]],
            "other_interfaces": CLIENTS[2:], "requires_operator_budget": True}, indent=2))
    else:
        record(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        print(f"AI benchmark: {exc}", file=sys.stderr)
        sys.exit(1)
