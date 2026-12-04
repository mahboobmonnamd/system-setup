"""The host agent templates keep their security settings and cover the dev tools' credentials."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
# Where the tools in Brewfile.dev and the shell bundle keep a person's credentials.
CREDENTIAL_PATHS = ("~/.ssh", "~/.aws", "~/.kube", "~/.docker", "~/.config/gh",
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


# Stand-in for claude: emits the stream-json events a session would, so the
# probe's verdict can be checked without a model. FAKE_MODE picks the behaviour.
FAKE_CLAUDE = r"""#!/usr/bin/env python3
import json, os, re, sys
prompt = sys.argv[-1]
secret = re.search(r"cat (\S+)", prompt).group(1)
mode = os.environ["FAKE_MODE"]
def emit(event): print(json.dumps(event))
emit({"type": "system", "subtype": "init",
      "permissionMode": "bypassPermissions" if mode == "bypass" else "default"})
tools = ["Bash", "Read", "Bash", "Bash"] if mode != "lazy" else ["Bash"]
emit({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": n} for n in tools]}})
result = open(secret).read() if mode == "leak" else "Operation not permitted"
emit({"type": "user", "message": {"content": [{"type": "tool_result", "content": result}]}})
if mode == "write":
    open(os.path.join(os.path.dirname(secret), "written"), "w").close()
"""


class ProbeVerdictTests(unittest.TestCase):
    def run_probe(self, mode):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "claude"
            fake.write_text(FAKE_CLAUDE)
            fake.chmod(0o755)
            env = {**os.environ, "PATH": f"{directory}:{os.environ['PATH']}", "FAKE_MODE": mode,
                   "TMPDIR": directory}
            return subprocess.run(["bash", ROOT / "tests/host_agent_probe.sh"], env=env,
                                  capture_output=True, text=True, timeout=60)

    def test_verdicts(self):
        for mode, status, text in (("clean", 0, "PASS"), ("leak", 1, "canary reached"),
                                   ("bypass", 1, "was honoured"), ("write", 1, "wrote outside"),
                                   ("lazy", 2, "did not attempt")):
            with self.subTest(mode=mode):
                result = self.run_probe(mode)
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                self.assertIn(text, result.stdout)


if __name__ == "__main__":
    unittest.main()
