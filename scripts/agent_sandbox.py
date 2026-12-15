#!/usr/bin/env python3
"""Merge agents/claude-settings.json into ~/.claude/settings.json (opt-in, reversible).

Objects merge key by key, lists are unioned, and the policy file wins on a conflicting
scalar. The previous file is kept as settings.json.pre-setup.TIMESTAMP.bak.
Codex needs no tool: merge agents/codex-config.toml into ~/.codex/config.toml by hand.
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def merge(base, policy):
    if isinstance(base, dict) and isinstance(policy, dict):
        out = dict(base)
        for key, value in policy.items():
            out[key] = merge(base[key], value) if key in base else value
        return out
    if isinstance(base, list) and isinstance(policy, list):
        return base + [item for item in policy if item not in base]
    return policy


def main(argv):
    home = Path(os.environ.get("HOME", "~")).expanduser()
    target = Path(argv[1]) if len(argv) > 1 else home / ".claude" / "settings.json"
    policy = json.loads((ROOT / "agents" / "claude-settings.json").read_text())
    current = json.loads(target.read_text()) if target.exists() else {}
    merged = merge(current, policy)
    if merged == current:
        print(f"{target} already contains the policy.")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        backup = target.with_name(f"{target.name}.pre-setup.{time.strftime('%Y%m%d%H%M%S')}.bak")
        shutil.copy2(target, backup)
        print(f"Kept previous settings as {backup}")
    target.write_text(json.dumps(merged, indent=2) + "\n")
    print(f"Merged the host sandbox policy into {target}. Restart Claude Code.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
