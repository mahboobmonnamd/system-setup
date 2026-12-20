"""Regression tests for the one-command Mac Git/SSH setup."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GitSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.home = base / "home with spaces"
        self.home.mkdir()
        self.bin = base / "bin"
        self.bin.mkdir()
        self.ssh_add_log = base / "ssh-add.log"

        shims = {
            "uname": "echo Darwin",
            "dscl": "echo 'UserShell: /bin/zsh'",
            "ssh-agent": 'echo "SSH_AUTH_SOCK=/tmp/ssh-agent-test; export SSH_AUTH_SOCK;"',
            "ssh-add": 'echo "$*" >> "$SSH_ADD_LOG"',
            "pbcopy": "cat >/dev/null",
            "stow": 'echo "$*" >> "$STOW_LOG"; mkdir -p "$HOME/.ssh"; ln -s "$REPO_ROOT/stow/ssh/.ssh/config" "$HOME/.ssh/config"',
        }
        for name, body in shims.items():
            path = self.bin / name
            path.write_text("#!/bin/sh" + chr(10) + body + chr(10), encoding="utf-8")
            path.chmod(0o700)

        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "SSH_ADD_LOG": str(self.ssh_add_log),
            "STOW_LOG": str(base / "stow.log"),
            "REPO_ROOT": str(ROOT),
        }

    def install_existing_personal_key(self, profile="personal"):
        ssh = self.home / ".ssh"
        ssh.mkdir(mode=0o700, exist_ok=True)
        private = ssh / f"id_ed25519_{profile}"
        private.write_text("test private key placeholder", encoding="utf-8")
        private.chmod(0o600)
        (ssh / f"id_ed25519_{profile}.pub").write_text(
            "ssh-ed25519 AAAATEST fixture@mac", encoding="utf-8"
        )

    def run_setup(self, profile="personal", input_lines=None):
        return subprocess.run(
            ["bash", str(ROOT / "scripts/git_setup.sh"), profile],
            cwd=ROOT,
            env=self.env,
            input=chr(10).join(input_lines or ["Mahboob", "mahboob@example.com", "Y", ""]),
            capture_output=True,
            text=True,
        )

    def test_setup_links_managed_ssh_config_with_stow(self):
        self.install_existing_personal_key()
        original_config = self.home / ".ssh/config"
        original_config.write_text("Host local-machine\n  HostName example.test\n", encoding="utf-8")

        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        config = self.home / ".ssh/config"
        self.assertTrue(config.is_symlink())
        self.assertIn("IdentityFile ~/.ssh/id_ed25519_personal", config.read_text())
        backups = list((self.home / ".ssh").glob("config.pre-stow.*"))
        self.assertEqual(len(backups), 1)
        self.assertIn("Host local-machine", backups[0].read_text())
        self.assertIn("--apple-use-keychain", self.ssh_add_log.read_text())
        self.assertTrue((self.home / ".ssh/config.local").exists())
        self.assertIn("ssh -T git@github.com", result.stdout + result.stderr)
        self.assertIn("--restow ssh", (Path(self.env["STOW_LOG"])).read_text())

    def test_stow_conflict_stops_before_git_identity_or_keychain_changes(self):
        self.install_existing_personal_key()
        ssh = self.home / ".ssh"
        ssh.mkdir(mode=0o700, exist_ok=True)
        external = self.home.parent / "external-ssh-config"
        external.write_text("Host keep-me\n", encoding="utf-8")
        (ssh / "config").symlink_to(external)

        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SSH config setup failed", result.stderr)
        self.assertFalse((self.home / ".config/git/identity-personal.gitconfig").exists())
        self.assertFalse(self.ssh_add_log.exists())
        self.assertEqual(external.read_text(), "Host keep-me\n")


if __name__ == "__main__":
    unittest.main()
