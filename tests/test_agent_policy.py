"""The host agent templates keep their security settings and cover the dev tools' credentials."""

import json
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()


class AgentSandboxMergeTests(unittest.TestCase):
    def run_merge(self, current):
        import os, subprocess, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "settings.json"
            if current is not None:
                target.write_text(json.dumps(current))
            subprocess.run(["python3", str(ROOT / "scripts/agent_sandbox.py"), str(target)],
                           check=True, capture_output=True, text=True)
            return json.loads(target.read_text()), sorted(p.name for p in Path(tmp).iterdir())

    def test_merge_keeps_user_settings_and_applies_the_policy(self):
        merged, files = self.run_merge({"model": "x", "permissions": {"deny": ["Read(~/mine)"]},
                                        "sandbox": {"enabled": False}})
        self.assertEqual(merged["model"], "x")
        self.assertIn("Read(~/mine)", merged["permissions"]["deny"])
        self.assertIn("Read(~/.ssh/**)", merged["permissions"]["deny"])
        self.assertIs(merged["sandbox"]["enabled"], True)
        self.assertEqual(len(files), 2)  # settings plus one backup

    def test_new_file_and_idempotent_rerun(self):
        merged, files = self.run_merge(None)
        self.assertEqual(merged, json.loads((ROOT / "agents/claude-settings.json").read_text()))
        self.assertEqual(files, ["settings.json"])
        again, _ = self.run_merge(merged)
        self.assertEqual(again, merged)


class WorktreeRuleTests(unittest.TestCase):
    def test_the_builtin_worktree_tool_is_denied_and_the_rule_names_the_repo_path(self):
        settings = json.loads((ROOT / "agents/claude-settings.json").read_text())
        self.assertIn("EnterWorktree", settings["permissions"]["deny"])
        rules = (ROOT / "agents/global/instructions.md").read_text()
        self.assertIn("worktrees/TASK", rules)
        self.assertIn("## Cleanup", rules)
        self.assertNotIn("managed guest task", rules)
