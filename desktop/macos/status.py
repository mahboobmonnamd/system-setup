#!/usr/bin/env python3
"""Read-only terminal view of the same host and guest metrics as DevMonitor."""
import argparse
import datetime
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import devmon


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
        lines.append(f"  {provider['id'].capitalize()}")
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
                f"{tokens[key]:,} {key.replace('_', ' ')}" for key in devmon.TOKEN_FIELDS)
                + f" ({', '.join(tokens['sources'])})")
    status = guest["status"]
    lines.extend(["", f"Linux VM: {status.replace('_', ' ')}"])
    if status == "ok":
        if guest.get("workspace_mode") == "shared":
            lines.append("  Source: Mac-shared workspace")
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



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac-only", action="store_true", help="skip the guest")
    parser.add_argument("--json", action="store_true", help="print the shared JSON snapshot")
    parser.add_argument("--task-names", action="store_true", help="include active guest task names")
    args = parser.parse_args()
    report = devmon.host_snapshot(devctl=None if args.mac_only else ROOT / "scripts/devctl",
                                  task_names=args.task_names)
    print(json.dumps(report, allow_nan=False) if args.json else format_snapshot(report))


if __name__ == "__main__":
    main()
