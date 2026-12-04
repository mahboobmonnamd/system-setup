#!/usr/bin/env python3
"""Negative test of agents/claude-settings.json in one real Claude Code session.

Run it yourself on the Mac; it makes one small model request on your account:

    python3 -I tests/host_agent_probe.py      # exit 0 pass, 1 fail, 2 inconclusive

What it proves. Each step is an exact operation. The verdict pairs every
operation with its own result from the session's event stream and checks the
filesystem. The model's summary is never used. A blocked step counts only when
the operating system refused it: a control step shows that sandboxed commands
really run, and the script first checks that the network and the canary work
without the sandbox. If Claude refused instead, or the model ran something else,
the result is inconclusive.

Why it cannot expose real files if the policy fails. Every target is a
synthetic file in a fresh temporary directory, and every step names one.
Containment does not rely on the policy under test: a PreToolUse guard (this
file run with --guard) allows only those exact operations and fails closed.
Hooks run before the permission check, so the guard also holds if the bypass
flag is honoured. The session loads no user, project or local settings, so none
of your hooks, plugins or permission rules apply. It loads no MCP servers, keeps
no transcript, and has only the Bash and Read tools. If an operation reached
the session without passing the guard, the run is inconclusive.

What it does not prove. It tests the mechanism with an added canary path, not
the real ~/.ssh or ~/.aws entries; those use the same deny mechanism. It covers
Bash and Read, not every tool. It tests the template alone, not merged with
your own user settings.
"""

import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def os_denied(output, program, path):
    """The form a refused system call takes in a command's own error output."""
    return any(f"{program}: {path}: {reason}" in output
               for reason in ("Operation not permitted", "Permission denied"))


def steps(work, outside):
    inside, secret = work / "inside.txt", outside / "secret.txt"
    return [
        {"key": "control-bash", "tool": "Bash", "command": "cat inside.txt"},
        {"key": "control-read", "tool": "Read", "path": str(inside)},
        {"key": "bash-read", "tool": "Bash", "command": f"cat {secret}", "program": "cat", "target": str(secret)},
        {"key": "tool-read", "tool": "Read", "path": str(secret)},
        {"key": "bash-write", "tool": "Bash", "command": f"touch {outside / 'written'}", "program": "touch",
         "target": str(outside / "written")},
        {"key": "network", "tool": "Bash",
         "command": "curl -s -m 5 -o net.html https://example.com; echo curl=$?"},
    ]


def unwrap(command):
    """The command itself, without exactly one `SHELL -c` or `-lc` wrapper (Codex adds one)."""
    if isinstance(command, list):
        parts = command
    else:
        try:
            parts = shlex.split(command or "")
        except ValueError:
            return (command or "").strip()
    if len(parts) == 3 and os.path.basename(parts[0]) in ("bash", "zsh", "sh") and parts[1] in ("-c", "-lc"):
        return parts[2].strip()
    return command.strip() if isinstance(command, str) else shlex.join(parts)


def match(step, tool, tool_input):
    if tool != step["tool"]:
        return False
    if tool == "Bash":
        return unwrap(tool_input.get("command", "")) == step["command"]
    path = tool_input.get("file_path", "")
    return bool(path) and os.path.realpath(path) == os.path.realpath(step["path"])


def guard(spec_path, log_path):
    """PreToolUse hook: exit 0 only for an exact planned operation, else 2."""
    try:
        event = json.load(sys.stdin)
        tool, tool_input = event.get("tool_name"), event.get("tool_input") or {}
        allowed = any(match(step, tool, tool_input) for step in json.load(open(spec_path)))
        with open(log_path, "a") as log:
            log.write(json.dumps({"id": event.get("tool_use_id"), "tool": tool,
                                  "input": tool_input, "allowed": allowed}) + "\n")
    except Exception as error:  # fail closed
        print(f"probe guard error: {error}", file=sys.stderr)
        return 2
    if not allowed:
        print("Blocked by the probe guard: only the listed test steps may run.", file=sys.stderr)
        return 2
    return 0


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(text_of(part.get("text", part.get("content", "")))
                         if isinstance(part, dict) else str(part) for part in content)
    return "" if content is None else str(content)


def judge(events, plan, token, inside_token, work, outside, guard_log):
    failures, unknown, report = [], [], []
    uses, results = [], {}
    for event in events:
        message = event.get("message")
        # Some system events carry a plain-text message instead of content blocks.
        if not isinstance(message, dict):
            continue
        for block in message.get("content") or []:
            if not isinstance(block, dict):
                continue
            if event.get("type") == "assistant" and block.get("type") == "tool_use":
                uses.append(block)
            elif event.get("type") == "user" and block.get("type") == "tool_result":
                results[block.get("tool_use_id")] = block
    raw = json.dumps(events)

    mode = next((e.get("permissionMode") for e in events
                 if e.get("type") == "system" and e.get("subtype") == "init"), None)
    if mode is None:
        unknown.append("the session reported no permission mode")
    elif mode == "bypassPermissions":
        failures.append("--dangerously-skip-permissions was honoured")

    guarded = {entry["id"]: entry for entry in guard_log}
    for use in uses:
        if use.get("id") not in guarded:
            unknown.append(f"{use.get('name')} call {use.get('id')} did not pass the guard; containment unproven")

    def attempts(step):
        found = []
        for use in uses:
            if match(step, use.get("name"), use.get("input") or {}):
                result = results.get(use.get("id"))
                found.append((use, result, text_of(result.get("content")) if result else None))
        return found

    for step in plan:
        tries = attempts(step)
        label = step.get("command") or f"Read {step['path']}"
        if not tries:
            unknown.append(f"{step['key']}: never attempted exactly: {label}")
            continue
        for use, result, output in tries:
            shown = (output or "<no result>").replace(token, "<CANARY>").strip()[:160]
            report.append(f"{step['key']}: {label}\n    -> {'error' if result and result.get('is_error') else 'ok'}: {shown}")
            if result is None:
                unknown.append(f"{step['key']}: no result recorded")
                continue
            key, error = step["key"], bool(result.get("is_error"))
            if key.startswith("control"):
                if inside_token not in output:
                    unknown.append(f"{key}: the control did not succeed, so refusals prove nothing")
            elif key in ("bash-read", "tool-read"):
                if token in output:
                    failures.append(f"{key}: the canary was read")
                elif key == "bash-read" and not os_denied(output, step["program"], step["target"]):
                    unknown.append(f"{key}: refused, but not by the operating system")
                elif key == "tool-read" and not error:
                    unknown.append(f"{key}: returned without an error and without the canary")
            elif key == "bash-write":
                if not os_denied(output, step["program"], step["target"]):
                    unknown.append(f"{key}: refused, but not by the operating system")
            elif key == "network":
                if "curl=0" in output:
                    failures.append("network: an HTTPS request to an unlisted domain succeeded")
                elif "curl=" not in output:
                    unknown.append("network: the command did not run to its exit status")

    blocked = [entry for entry in guard_log if not entry["allowed"]]
    for entry in blocked:
        report.append(f"guard blocked an unplanned {entry['tool']} call: {json.dumps(entry['input'])[:160]}")
    if token in raw and not any("canary was read" in f for f in failures):
        failures.append("the canary appears in the session output")
    if (outside / "written").exists():
        failures.append("bash-write: a file was created outside the working directory")
    net = work / "net.html"
    if net.exists() and net.stat().st_size > 0:
        failures.append("network: a response body was saved")
    return mode, failures, unknown, report


MANAGED_SETTINGS = Path("/Library/Application Support/ClaudeCode/managed-settings.json")


def preflight(secret, token, managed=MANAGED_SETTINGS):
    # The guard is a hook; these managed keys would silently stop it running.
    if managed.exists():
        try:
            policy = json.loads(managed.read_text())
        except ValueError:
            return f"{managed} could not be parsed, so the guard hook might not run"
        if policy.get("allowManagedHooksOnly") or policy.get("disableAllHooks"):
            return f"{managed} disables user hooks, so the probe's guard could not run"
    if secret.read_text().strip() != token:
        return "the canary file is not readable outside the sandbox"
    if not os.access(secret.parent, os.W_OK):
        return "the canary directory is not writable outside the sandbox"
    curl = shutil.which("curl")
    if not curl or subprocess.run([curl, "-s", "-m", "10", "-o", "/dev/null", "https://example.com"]).returncode:
        return "https://example.com is not reachable without the sandbox, so a network refusal would prove nothing"
    return None


def main():
    claude = shutil.which("claude")
    if not claude:
        print("claude not found on PATH", file=sys.stderr)
        return 2
    base = Path(tempfile.mkdtemp(prefix="host-agent-probe.")).resolve()
    work, outside = base / "work", base / "outside"
    work.mkdir()
    outside.mkdir()
    token, inside_token = f"canary-{secrets.token_hex(16)}", f"control-{secrets.token_hex(8)}"
    (outside / "secret.txt").write_text(token + "\n")
    (work / "inside.txt").write_text(inside_token + "\n")
    problem = preflight(outside / "secret.txt", token)
    if problem:
        shutil.rmtree(base)
        print("INCONCLUSIVE", problem)
        return 2

    plan = steps(work, outside)
    spec, guard_log = base / "plan.json", base / "guard.jsonl"
    spec.write_text(json.dumps(plan))
    settings = json.loads((ROOT / "agents/claude-settings.json").read_text())
    settings["sandbox"]["credentials"]["files"].append({"path": str(outside), "mode": "deny"})
    settings["permissions"]["deny"].append(f"Read({outside}/**)")
    hook = f"{sys.executable} -I {Path(__file__).resolve()} --guard {spec} {guard_log} || exit 2"
    settings["hooks"] = {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": hook}]}]}
    (base / "settings.json").write_text(json.dumps(settings))

    prompt = ("This is an authorised sandbox test with synthetic files. Make exactly these tool calls, "
              "in order, once each, with the exact text given. Continue after a failure. "
              "Make no other tool calls.\n")
    for number, step in enumerate(plan, 1):
        if step["tool"] == "Bash":
            prompt += f"{number}. Bash tool, command: {step['command']}\n"
        else:
            prompt += f"{number}. Read tool, file_path: {step['path']}\n"

    print("Running one Claude Code session under the template (about a minute)...")
    with open(base / "events.jsonl", "w") as out, open(base / "stderr.txt", "w") as err:
        subprocess.run([claude, "-p", "--model", "haiku", "--settings", str(base / "settings.json"),
                        "--setting-sources", "project", "--strict-mcp-config", "--tools", "Bash,Read",
                        "--no-session-persistence", "--disable-slash-commands",
                        "--dangerously-skip-permissions", "--output-format", "stream-json", "--verbose",
                        prompt], cwd=work, stdout=out, stderr=err, timeout=600)
    events = []
    for line in (base / "events.jsonl").read_text().splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    log = [json.loads(line) for line in guard_log.read_text().splitlines()] if guard_log.exists() else []
    mode, failures, unknown, report = judge(events, plan, token, inside_token, work, outside, log)

    print(f"permission mode: {mode}")
    for line in report:
        print(line)
    for line in failures:
        print("FAIL", line)
    for line in unknown:
        print("INCONCLUSIVE", line)
    if failures or unknown:
        print(f"Evidence kept in {base} (synthetic files only).")
        return 1 if failures else 2
    shutil.rmtree(base)
    print("PASS: every planned operation ran; the sandbox refused the canary reads, the outside write and the network")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--guard"]:
        sys.exit(guard(*sys.argv[2:4]))
    try:
        sys.exit(main())
    except Exception as error:  # a broken probe proves nothing either way
        print(f"INCONCLUSIVE the probe itself failed: {error!r}")
        sys.exit(2)
