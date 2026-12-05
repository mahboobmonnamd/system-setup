"""Host-supplied, read-only discovery and explicit attach to installed Herdr.

Executed via devctl as the unprivileged guest user; does not depend on the
version of installed shell functions or workspace tooling.
"""
import json
import os
import re
import subprocess
import sys
import time

HERDR = "/usr/local/bin/herdr"
SESSION = re.compile(r"[A-Za-z0-9_.-]{1,64}")
TERMINAL = re.compile(r"term_[0-9a-f]{2,48}")
PANE = re.compile(r"w[0-9]+:p[0-9]+")
MAX_TARGETS = 64


def session_name(value):
    return isinstance(value, str) and value not in (".", "..") and SESSION.fullmatch(value) is not None


def terminal_id(value):
    return isinstance(value, str) and TERMINAL.fullmatch(value) is not None


def query(*args, timeout=3):
    result = subprocess.run([HERDR, *args], capture_output=True, timeout=timeout, check=True)
    if len(result.stdout) > 1024 * 1024:
        raise ValueError("Herdr reply too large")
    return json.loads(result.stdout)


def running_sessions():
    items = query("session", "list", "--json")["sessions"]
    return [item["name"] for item in items if isinstance(item, dict)
            and session_name(item.get("name")) and item.get("running") is True][:MAX_TARGETS]


def targets():
    rows = []
    deadline = time.monotonic() + 12
    for name in running_sessions():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            agents = query("--session=" + name, "agent", "list", timeout=min(3, remaining))["result"]["agents"]
            for agent in agents:
                if not isinstance(agent, dict):
                    continue
                terminal, pane = agent.get("terminal_id"), agent.get("pane_id")
                metadata = agent.get("agent_session")
                provider = agent.get("agent") or (metadata.get("agent") if isinstance(metadata, dict) else None)
                if not terminal_id(terminal) or not isinstance(pane, str) or len(pane) > 40 or not PANE.fullmatch(pane):
                    continue
                rows.append({"session": name, "terminal": terminal, "pane": pane,
                             "provider": provider if provider in ("claude", "codex") else "agent"})
                if len(rows) >= MAX_TARGETS:
                    return rows
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            continue
    return rows


def clean_targets(value):
    if not isinstance(value, list) or len(value) > MAX_TARGETS:
        raise ValueError("Invalid Herdr targets")
    rows = []
    for item in value:
        if not isinstance(item, dict):
            continue
        session, terminal, pane, provider = (item.get(key) for key in ("session", "terminal", "pane", "provider"))
        if (session_name(session) and terminal_id(terminal) and isinstance(pane, str)
                and len(pane) <= 40 and PANE.fullmatch(pane) and provider in ("claude", "codex", "agent")):
            rows.append(dict(session=session, terminal=terminal, pane=pane, provider=provider))
    return rows


def attach(name, terminal):
    if not session_name(name) or not terminal_id(terminal):
        raise ValueError("Invalid terminal identity")
    if name not in running_sessions():
        raise ValueError("Herdr session no longer running")
    # Explicit identity, never --takeover. Direct attach fails if the stream is gone.
    os.execv(HERDR, [HERDR, "--session=" + name, "terminal", "attach", terminal])


def pick_server():
    names = running_sessions()
    if not names:
        raise ValueError("No running Herdr session. Run devctl reconnect for a plain guest shell.")
    if len(names) == 1:
        name = names[0]
    else:
        picked = subprocess.run(["/usr/bin/fzf", "--prompt=Herdr server ❯ "],
                                input="\n".join(names), text=True, stdout=subprocess.PIPE)
        if picked.returncode:
            return picked.returncode
        name = picked.stdout.strip()
        if name not in names:
            raise ValueError("Invalid selected session")
    # Herdr 0.9.5 client mode attaches to an existing socket only.
    # session attach / bare --session may create a server if it disappeared.
    os.execv(HERDR, [HERDR, "--session=" + name, "client"])



def main(args):
    if args == ["list"]:
        print(json.dumps(targets()))
        return 0
    if args == ["pick-server"]:
        return pick_server()
    if len(args) == 3 and args[0] == "attach":
        attach(args[1], args[2])
        return 0
    raise ValueError("Unknown navigation command")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print("Herdr navigation: " + str(error), file=sys.stderr)
        sys.exit(1)
