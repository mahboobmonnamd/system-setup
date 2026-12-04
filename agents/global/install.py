#!/usr/bin/env python3
"""Install the shared agent instructions and role agents for Claude Code and Codex.

Only files carrying the marker below, and one marked block in Codex's AGENTS.md, are
ever replaced. Settings, CLAUDE.md and anything you wrote yourself are left alone.
"""

import os
from pathlib import Path
import sys
import tempfile
import time


SOURCE = Path(__file__).resolve().parent
MARKER = "managed by system-setup"
START, END = "<!-- system-setup:start -->", "<!-- system-setup:end -->"
ROLES = ("architect", "implementer", "reader")
CODEX_INSTRUCTION_LIMIT = 32 * 1024


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with open(handle, "w", encoding="utf-8", newline="") as output:
            output.write(text)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read(path):
    with open(path, encoding="utf-8", newline="") as source:
        return source.read()


def install_owned(path, text):
    """A file of ours: create it, or refresh it while it still carries the marker."""
    if os.path.lexists(path):
        if path.is_symlink() or not path.is_file() or MARKER not in read(path):
            print(f"Kept your own {path}")
            return
        if read(path) == text:
            return
    write(path, text)
    print(f"Installed {path}")


def install_block(path, body):
    """Codex has one global instructions file, so only our marked block in it is ours."""
    if path.is_symlink() and not path.exists():
        print(f"Not changed: {path} is a link to a file that does not exist.", file=sys.stderr)
        return False
    path = Path(os.path.realpath(path))
    previous = read(path) if path.exists() else ""
    block = f"{START}\n{body.rstrip()}\n{END}"
    counts = previous.count(START), previous.count(END)
    if counts == (0, 0):
        gap = "" if not previous else ("\n" if previous.endswith("\n") else "\n\n")
        updated = f"{previous}{gap}{block}\n"
    elif counts == (1, 1) and previous.index(START) < previous.index(END):
        updated = previous[:previous.index(START)] + block + previous[previous.index(END) + len(END):]
    else:
        print(f"Not changed: the system-setup markers in {path} are damaged. Repair or remove them.",
              file=sys.stderr)
        return False
    if updated != previous:
        if previous and counts == (0, 0):
            backup = path.with_name(f"{path.name}.pre-setup.{time.strftime('%Y%m%d%H%M%S')}.bak")
            write(backup, previous)
            print(f"Copied your previous {path.name} to {backup}")
        write(path, updated)
        print(f"Updated the system-setup block in {path}")
    if len(updated.encode("utf-8")) > CODEX_INSTRUCTION_LIMIT:
        print(f"Warning: {path} is over 32 KiB; Codex may not read all of it.", file=sys.stderr)
    return True


def main():
    home = Path.home()
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    instructions = read(SOURCE / "instructions.md")
    install_owned(claude / "rules/system-setup.md", f"<!-- {MARKER}: delete this line to keep your own edits -->\n{instructions}")
    for role in ROLES:
        install_owned(claude / f"agents/{role}.md", read(SOURCE / f"claude-{role}.md"))
        install_owned(codex / f"agents/{role}.toml", read(SOURCE / f"codex-{role}.toml"))
    installed = install_block(codex / "AGENTS.md", instructions)
    override = codex / "AGENTS.override.md"
    if override.is_file() and override.stat().st_size:
        print(f"Warning: Codex reads {override} instead of AGENTS.md; the shared block is not applied.",
              file=sys.stderr)
    return 0 if installed else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, UnicodeError) as exc:
        print(f"Could not install the agent instructions: {exc}", file=sys.stderr)
        sys.exit(1)
