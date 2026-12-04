"""The shared agent instructions install beside a person's own settings and never over them."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agents/global"


class InstallTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)

    def install(self, status=0, **extra):
        result = subprocess.run([sys.executable, "-I", SOURCE / "install.py"], capture_output=True,
                                text=True, env={"HOME": str(self.home), "PATH": os.environ["PATH"], **extra})
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def test_fresh_home_gets_rules_and_role_agents_and_a_rerun_changes_nothing(self):
        self.install()
        self.assertIn("Delegate by difficulty", (self.home / ".claude/rules/system-setup.md").read_text())
        self.assertIn("Delegate by difficulty", (self.home / ".codex/AGENTS.md").read_text())
        self.assertEqual(self.install().stdout, "")
        self.assertFalse((self.home / ".claude/CLAUDE.md").exists())
        self.assertFalse((self.home / ".claude/settings.json").exists())

    def test_existing_instructions_survive_and_only_the_marked_block_is_refreshed(self):
        path = self.home / ".codex/AGENTS.md"
        path.parent.mkdir()
        path.write_text("My own workflow\n")
        self.install()
        text = path.read_text()
        self.assertTrue(text.startswith("My own workflow\n"))
        self.assertEqual([p.read_text() for p in path.parent.glob("AGENTS.md.pre-setup.*")], ["My own workflow\n"])
        path.write_text(text.replace("Delegate by difficulty", "stale") + "After the block\n")
        self.install()
        refreshed = path.read_text()
        self.assertIn("Delegate by difficulty", refreshed)
        self.assertNotIn("stale", refreshed)
        self.assertTrue(refreshed.startswith("My own workflow\n"))
        self.assertTrue(refreshed.endswith("After the block\n"))

    def test_damaged_markers_leave_the_instructions_file_alone(self):
        path = self.home / ".codex/AGENTS.md"
        path.parent.mkdir()
        path.write_text("<!-- system-setup:start -->\nhalf\n")
        self.install(status=1)
        self.assertEqual(path.read_text(), "<!-- system-setup:start -->\nhalf\n")

    def test_a_failed_write_leaves_nothing_that_blocks_the_next_run(self):
        codex = self.home / ".codex"
        (codex / "AGENTS.md").mkdir(parents=True)
        self.assertNotIn("Traceback", self.install(status=1).stderr)
        (codex / "AGENTS.md").rmdir()
        (codex / ".AGENTS.md.interrupted").write_text("partial")
        self.install()
        self.assertIn("Delegate by difficulty", (codex / "AGENTS.md").read_text())

    def test_a_dangling_link_is_left_alone(self):
        path = self.home / ".codex/AGENTS.md"
        path.parent.mkdir()
        path.symlink_to(self.home / "missing/notes.md")
        self.install(status=1)
        self.assertFalse((self.home / "missing").exists())

    def test_a_linked_instructions_file_stays_linked(self):
        real = self.home / "dotfiles.md"
        real.write_text("Linked workflow\n")
        path = self.home / ".codex/AGENTS.md"
        path.parent.mkdir()
        path.symlink_to(real)
        self.install()
        self.assertTrue(path.is_symlink())
        self.assertIn("Delegate by difficulty", real.read_text())

    def test_your_own_agent_files_are_kept(self):
        own = self.home / ".claude/agents/reader.md"
        own.parent.mkdir(parents=True)
        own.write_text("mine\n")
        self.assertIn(f"Kept your own {own}", self.install().stdout)
        self.assertEqual(own.read_text(), "mine\n")

    def test_configured_directories_are_respected(self):
        self.install(CLAUDE_CONFIG_DIR=str(self.home / "c"), CODEX_HOME=str(self.home / "x"))
        self.assertTrue((self.home / "c/agents/architect.md").is_file())
        self.assertTrue((self.home / "x/agents/architect.toml").is_file())
        self.assertFalse((self.home / ".claude").exists())


class ProvisionTests(unittest.TestCase):
    def test_every_source_file_is_sent_to_the_guest_and_installed_as_the_agent(self):
        devctl = (ROOT / "scripts/devctl").read_text()
        for path in SOURCE.iterdir():
            if path.is_file() and not path.name.startswith("."):
                self.assertIn(f'"{path.name}"', devctl)
        provision = (ROOT / "vm/provision.sh").read_text()
        self.assertIn("as_agent /usr/bin/python3 -I /usr/local/share/devbox/agents/install.py", provision)


class RoleTests(unittest.TestCase):
    def test_each_role_names_a_model_in_both_tools(self):
        models = {"architect": ("opus", "gpt-6.2-astra"), "implementer": ("sonnet", "gpt-6.2-sol"),
                  "reader": ("haiku", "gpt-6-luna")}
        for role, (claude, codex) in models.items():
            text = (SOURCE / f"claude-{role}.md").read_text()
            self.assertIn(f"\nname: {role}\n", text)
            self.assertIn(f"\nmodel: {claude}\n", text)
            config = tomllib.loads((SOURCE / f"codex-{role}.toml").read_text())
            self.assertEqual((config["name"], config["model"]), (role, codex))
            self.assertTrue(config["description"] and config["developer_instructions"])


if __name__ == "__main__":
    unittest.main()
