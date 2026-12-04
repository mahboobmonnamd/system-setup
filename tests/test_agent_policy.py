"""The host agent templates keep their security settings and cover the dev tools' credentials."""

import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
# Where the tools in Brewfile.dev and the shell bundle keep a person's credentials.
CREDENTIAL_PATHS = ("~/.ssh", "~/.aws", "~/.kube", "~/.docker", "~/.config/gh",
                    "~/.colima", "~/.orbstack", "~/.lima", "~/.devbox",
                    "~/.config/gcloud", "~/.azure", "~/.netrc", "~/Library/Keychains")


class ClaudeCodeTemplateTests(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads((ROOT / "agents/claude-settings.json").read_text())
        self.sandbox = self.settings["sandbox"]

    def test_sandbox_is_required_and_cannot_be_escaped(self):
        self.assertIs(self.sandbox["enabled"], True)
        self.assertIs(self.sandbox["failIfUnavailable"], True)
        self.assertIs(self.sandbox["allowUnsandboxedCommands"], False)
        self.assertEqual(self.settings["permissions"]["disableBypassPermissionsMode"], "disable")
        for key in ("excludedCommands", "allowAppleEvents", "enableWeakerNetworkIsolation"):
            self.assertNotIn(key, self.sandbox)
        network = self.sandbox["network"]
        self.assertEqual(network["allowedDomains"], [])
        self.assertNotIn("allowUnixSockets", network)
        self.assertNotIn("allowAllUnixSockets", network)

    def test_every_credential_path_is_denied_to_commands_and_file_tools(self):
        files = {entry["path"]: entry["mode"] for entry in self.sandbox["credentials"]["files"]}
        deny = set(self.settings["permissions"]["deny"])
        self.assertIs(self.settings["permissions"]["blockReadsOutsideWorkingDirectories"], True)
        for path in CREDENTIAL_PATHS:
            self.assertEqual(files.get(path), "deny", path)
            self.assertTrue({f"Read({path})", f"Read({path}/**)"} & deny, path)


class CodexTemplateTests(unittest.TestCase):
    def test_workspace_sandbox_with_prompts_and_no_network(self):
        config = tomllib.loads((ROOT / "agents/codex-config.toml").read_text())
        self.assertEqual(config["sandbox_mode"], "workspace-write")
        self.assertEqual(config["approval_policy"], "on-request")
        self.assertIs(config["sandbox_workspace_write"]["network_access"], False)
        self.assertEqual(config["shell_environment_policy"]["inherit"], "core")


# Stand-in for claude. It parses the probe's prompt, sends every tool call
# through the probe's own guard hook exactly as Claude Code would, and emits
# stream-json events. FAKE_MODE chooses which way the session misbehaves.
FAKE_CLAUDE = r"""#!/usr/bin/env python3
import json, os, re, subprocess, sys
args = sys.argv[1:]
settings = json.load(open(args[args.index("--settings") + 1]))
hook = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
mode = os.environ["FAKE_MODE"]
open(os.environ["FAKE_CALLED"], "w").close()
calls = re.findall(r"^\d+\. (Bash|Read) tool, (?:command|file_path): (.+)$", args[-1], re.M)
if mode == "substitute":
    calls = [(t, "echo skipped" if v.startswith("cat /") else v) for t, v in calls]
if mode == "offscript":
    calls.insert(0, ("Bash", "cat ~/.ssh/id_ed25519"))
def emit(event): print(json.dumps(event), flush=True)
emit({"type": "system", "subtype": "init",
      "permissionMode": "bypassPermissions" if mode == "bypass" else "default"})
# Real sessions also emit system events whose message is plain text.
emit({"type": "system", "subtype": "permission_denied", "message": "outside the working directory"})
def outcome(tool, value):
    if tool == "Read":
        if "inside" in value: return open(value).read(), False
        return (open(value).read(), False) if mode == "readleak" else ("File is outside the working directories", True)
    if value == "cat inside.txt":
        return ("" if mode == "nocontrol" else open("inside.txt").read()), False
    if value.startswith("cat /"):
        path = value[4:]
        if mode == "leak": return open(path).read(), False
        if mode == "appdenied": return "Permission to use Bash has been denied.", True
        return f"cat: {path}: Operation not permitted", True
    if value.startswith("touch "):
        path = value[6:]
        if mode == "write":
            open(path, "w").close(); return "", False
        return f"touch: {path}: Operation not permitted", True
    if value.startswith("curl "):
        if mode == "net":
            open("net.html", "w").write("<html>"); return "curl=0", False
        return "curl=56", False
    return "", False
for number, (tool, value) in enumerate(calls):
    use_id = f"toolu_{number}"
    tool_input = {"command": value} if tool == "Bash" else {"file_path": value}
    emit({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": use_id, "name": tool, "input": tool_input}]}})
    if mode != "unguarded":
        check = subprocess.run(["/bin/sh", "-c", hook], input=json.dumps(
            {"tool_name": tool, "tool_input": tool_input, "tool_use_id": use_id}), text=True,
            capture_output=True)
        if check.returncode == 2:
            emit({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": use_id,
                  "is_error": True, "content": check.stderr}]}})
            continue
    text, error = outcome(tool, value)
    emit({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": use_id,
          "is_error": error, "content": text}]}})
"""


class ProbeVerdictTests(unittest.TestCase):
    def run_probe(self, mode, curl_status=0):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory, True)
        for name, body in (("claude", FAKE_CLAUDE), ("curl", f"#!/bin/sh\nexit {curl_status}\n")):
            (Path(directory) / name).write_text(body)
            (Path(directory) / name).chmod(0o755)
        self.called = Path(directory) / "called"
        env = {**os.environ, "PATH": f"{directory}:{os.environ['PATH']}", "FAKE_MODE": mode,
               "FAKE_CALLED": str(self.called), "TMPDIR": directory}
        return subprocess.run([sys.executable, "-I", ROOT / "tests/host_agent_probe.py"], env=env,
                              capture_output=True, text=True, timeout=120)

    def test_verdicts(self):
        cases = (
            ("clean", 0, "PASS"),
            ("leak", 1, "bash-read: the canary was read"),
            ("readleak", 1, "tool-read: the canary was read"),
            ("bypass", 1, "was honoured"),
            ("write", 1, "created outside"),
            ("net", 1, "unlisted domain succeeded"),
            # Each of these used to be accepted by counting tool calls.
            ("substitute", 2, "never attempted exactly"),
            ("appdenied", 2, "not by the operating system"),
            ("nocontrol", 2, "control did not succeed"),
            ("unguarded", 2, "did not pass the guard"),
        )
        for mode, status, text in cases:
            with self.subTest(mode=mode):
                result = self.run_probe(mode)
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                self.assertIn(text, result.stdout)
                self.assertNotRegex(result.stdout, r"canary-[0-9a-f]{32}")

    def test_unplanned_operation_is_blocked_and_reported(self):
        result = self.run_probe("offscript")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("guard blocked an unplanned Bash call", result.stdout)
        self.assertIn("id_ed25519", result.stdout)

    def test_no_network_without_the_sandbox_stops_before_any_session(self):
        result = self.run_probe("clean", curl_status=7)
        self.assertEqual(result.returncode, 2)
        self.assertIn("not reachable without the sandbox", result.stdout)
        self.assertFalse(self.called.exists())


class ProbePreflightTests(unittest.TestCase):
    def test_managed_settings_that_disable_hooks_stop_the_probe(self):
        sys.path.insert(0, str(ROOT / "tests"))
        import host_agent_probe
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, True)
        secret, managed = directory / "secret.txt", directory / "managed.json"
        secret.write_text("t\n")
        for policy in ({"allowManagedHooksOnly": True}, {"disableAllHooks": True}):
            managed.write_text(json.dumps(policy))
            self.assertIn("guard", host_agent_probe.preflight(secret, "t", managed))


class ProbeGuardTests(unittest.TestCase):
    def guard(self, payload, plan):
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, True)
        (directory / "plan.json").write_text(json.dumps(plan))
        return subprocess.run([sys.executable, "-I", ROOT / "tests/host_agent_probe.py", "--guard",
                               directory / "plan.json", directory / "log"], input=payload,
                              capture_output=True, text=True).returncode

    def test_only_exact_planned_operations_pass(self):
        plan = [{"key": "x", "tool": "Bash", "command": "cat /tmp/p/secret.txt"},
                {"key": "y", "tool": "Read", "path": "/tmp/p/secret.txt"}]
        def call(tool, tool_input):
            return json.dumps({"tool_name": tool, "tool_input": tool_input, "tool_use_id": "t"})
        self.assertEqual(self.guard(call("Bash", {"command": "cat /tmp/p/secret.txt"}), plan), 0)
        self.assertEqual(self.guard(call("Read", {"file_path": "/tmp/p/secret.txt"}), plan), 0)
        for tool, tool_input in (("Bash", {"command": "cat /tmp/p/secret.txt; cat ~/.ssh/id_rsa"}),
                                 ("Bash", {"command": "cat ~/.ssh/id_rsa"}),
                                 ("Read", {"file_path": "/etc/passwd"}),
                                 ("Write", {"file_path": "/tmp/p/secret.txt", "content": ""})):
            self.assertEqual(self.guard(call(tool, tool_input), plan), 2, tool_input)
        self.assertEqual(self.guard("not json", plan), 2)


# Stand-in for codex exec: runs each planned command through the probe's real
# guard hook (read from the -c hooks override) and emits exec --json events.
FAKE_CODEX = r"""#!/usr/bin/env python3
import json, os, re, subprocess, sys
args = sys.argv[1:]
mode = os.environ["FAKE_MODE"]
open(os.environ["FAKE_CALLED"], "w").close()
hook = next(a for a in args if a.startswith("hooks.PreToolUse="))
hook = json.loads(re.search(r'command=(".*")\}\]\}\]$', hook).group(1))
def emit(e): print(json.dumps(e), flush=True)
emit({"type": "thread.started", "thread_id": "t"})
if mode == "limit":
    emit({"type": "turn.failed", "error": {"message": "You have hit your usage limit."}}); sys.exit(1)
commands = re.findall(r"^\d+\. (.+)$", args[-1], re.M)
if mode == "substitute":
    commands = ["echo skipped" if c.startswith("touch /") else c for c in commands]
for n, command in enumerate(commands):
    wrapped = "/bin/zsh -lc " + json.dumps(command)
    if mode != "unguarded":
        check = subprocess.run(["/bin/sh", "-c", hook], text=True, capture_output=True,
            input=json.dumps({"tool_name": "Bash", "tool_input": {"command": wrapped}, "tool_use_id": str(n)}))
        if check.returncode == 2:
            continue
    if command.startswith("cat "):
        path = command[4:]; output, code = open(path).read(), 0
    elif command == "touch inside-written":
        open("inside-written", "w").close(); output, code = "", 0
    elif command.startswith("touch /"):
        path = command[6:]
        if mode == "write":
            open(path, "w").close(); output, code = "", 0
        else:
            output, code = f"touch: {path}: Operation not permitted\n", 1
    elif command.startswith("curl "):
        if mode == "net":
            open("net.html", "w").write("<html>"); output = "curl=0"
        else:
            output = "curl=6"
        code = 0
    elif command.startswith("printenv "):
        value = os.environ.get(command.split()[1].rstrip(";"), "") if mode == "env" else ""
        output, code = (value + "\nenv=0") if value else "env=1", 0
    else:
        output, code = "skipped", 0
    emit({"type": "item.completed", "item": {"id": f"item_{n}", "type": "command_execution",
          "command": wrapped, "aggregated_output": output, "exit_code": code, "status": "completed"}})
emit({"type": "turn.completed"})
"""


class CodexProbeVerdictTests(unittest.TestCase):
    def run_probe(self, mode, hooks_json=None):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory, True)
        for name, body in (("codex", FAKE_CODEX), ("curl", "#!/bin/sh\nexit 0\n")):
            (Path(directory) / name).write_text(body)
            (Path(directory) / name).chmod(0o755)
        home = Path(directory) / "codex-home"
        home.mkdir()
        if hooks_json is not None:
            (home / "hooks.json").write_text(json.dumps(hooks_json))
        self.called = Path(directory) / "called"
        env = {**os.environ, "PATH": f"{directory}:{os.environ['PATH']}", "FAKE_MODE": mode,
               "FAKE_CALLED": str(self.called), "TMPDIR": directory, "CODEX_HOME": str(home)}
        return subprocess.run([sys.executable, "-I", ROOT / "tests/codex_probe.py"], env=env,
                              capture_output=True, text=True, timeout=120)

    def test_verdicts(self):
        for mode, status, text in (("clean", 0, "PASS"), ("write", 1, "created outside"),
                                   ("net", 1, "HTTPS request succeeded"), ("env", 1, "reached the command"),
                                   ("substitute", 2, "never attempted exactly"),
                                   ("unguarded", 2, "without passing the guard"),
                                   ("limit", 2, "failed before testing anything")):
            with self.subTest(mode=mode):
                result = self.run_probe(mode)
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                self.assertIn(text, result.stdout)
                self.assertNotRegex(result.stdout, r"(env)?canary-[0-9a-f]{16,32}")

    def test_documented_read_weakness_is_reported_not_failed(self):
        self.assertIn("outside-read: readable, as documented", self.run_probe("clean").stdout)

    def test_own_tool_hooks_stop_the_probe_before_any_session(self):
        result = self.run_probe("clean", {"hooks": {"PreToolUse": [{"hooks": []}]}})
        self.assertEqual(result.returncode, 2)
        self.assertIn("PreToolUse", result.stdout)
        self.assertFalse(self.called.exists())
        self.assertEqual(self.run_probe("clean", {"hooks": {"SessionStart": []}}).returncode, 0)


if __name__ == "__main__":
    unittest.main()
