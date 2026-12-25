#!/usr/bin/env python3
"""Merge agents/claude-settings.json into ~/.claude/settings.json (opt-in, reversible).

Objects merge key by key, lists are unioned, and the policy file wins on a conflicting
scalar. The known GitHub CLI deny entries are reconciled for the saved Personal
Mac selection only; other credentials stay denied. The previous file is kept as
settings.json.pre-setup.TIMESTAMP.bak.
Codex needs no tool: merge agents/codex-config.toml into ~/.codex/config.toml by hand.
"""
import copy
import json
import os
import shutil
import sys
import time
from pathlib import Path

from profiles import load_selection, native_mac

ROOT = Path(__file__).resolve().parents[1]
GH_PATH = "~/.config/gh"
GH_READ_DENY = f"Read({GH_PATH}/**)"
GH_FILE_DENY = {"path": GH_PATH, "mode": "deny"}


def merge(base, policy):
    if isinstance(base, dict) and isinstance(policy, dict):
        out = dict(base)
        for key, value in policy.items():
            out[key] = merge(base[key], value) if key in base else value
        return out
    if isinstance(base, list) and isinstance(policy, list):
        return base + [item for item in policy if item not in base]
    return policy


def personal_github_access():
    # Only a remembered Personal selection on a native Mac qualifies. An
    # explicit Work/other profile never relaxes the saved policy.
    if not native_mac() or os.environ.get("PROFILE", "") not in ("", "personal"):
        return False
    return load_selection().get("machine") == "personal"


def reconcile_github(settings, enabled):
    """Change only the exact managed GitHub CLI path entries."""
    sandbox = settings["sandbox"]
    if enabled:
        deny = settings["permissions"]["deny"]
        settings["permissions"]["deny"] = [entry for entry in deny if entry != GH_READ_DENY]
        files = sandbox["credentials"]["files"]
        sandbox["credentials"]["files"] = [entry for entry in files if entry != GH_FILE_DENY]
        filesystem = sandbox.setdefault("filesystem", {})
        allowed = filesystem.setdefault("allowRead", [])
        if GH_PATH not in allowed:
            allowed.append(GH_PATH)
    else:
        # The strict template restores both deny entries. Revoke the exact
        # exception on a transition from Personal to Work.
        filesystem = sandbox.get("filesystem", {})
        if GH_PATH in filesystem.get("allowRead", []):
            filesystem["allowRead"] = [entry for entry in filesystem["allowRead"] if entry != GH_PATH]
    return settings


def main(argv):
    home = Path(os.environ.get("HOME", "~")).expanduser()
    target = Path(argv[1]) if len(argv) > 1 else home / ".claude" / "settings.json"
    policy = json.loads((ROOT / "agents" / "claude-settings.json").read_text())
    current = json.loads(target.read_text()) if target.exists() else {}
    personal = personal_github_access()
    merged = reconcile_github(merge(copy.deepcopy(current), policy), personal)
    print("GitHub CLI access: " + ("Personal Mac exception" if personal else "restricted"))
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
