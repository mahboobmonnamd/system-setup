"""Exercise package-scoped preparation without changing the real account."""
import importlib.util
import os
from pathlib import Path
import stat
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("profiles", ROOT / "scripts/profiles.py")
profiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)


class StowSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "home with spaces"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, script in {
            "uname": 'printf "%s\\n" Darwin',
            "dscl": 'if [ "$LOGIN_SHELL" = unknown ]; then exit 1; fi; printf "UserShell: %s\\n" "$LOGIN_SHELL"',
            "stow": 'printf "%s\\n" "$@" > "$STOW_LOG"',
            "curl": 'echo "Unexpected download" >&2; exit 99',
        }.items():
            path = self.bin / name
            path.write_text("#!/bin/sh\n" + script + "\n")
            path.chmod(0o700)
        self.log = self.root / "stow.log"
        self.env = {**os.environ, "HOME": str(self.home), "PATH": str(self.bin) + ":/usr/bin:/bin",
                    "LOGIN_SHELL": "/bin/zsh", "STOW_LOG": str(self.log), "SHELL": "/bin/bash"}

    def run_stow(self, packages, shell="/bin/zsh", ok=True, extra_env=None):
        result = subprocess.run(["make", "stow", f"PACKAGES={packages}"], cwd=ROOT,
                                env={**self.env, "LOGIN_SHELL": shell, **(extra_env or {})},
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def test_preview_uses_same_stow_safety_options_as_apply(self):
        self.run_stow("git")
        applied = self.log.read_text().splitlines()
        with patch.dict(os.environ, self.env):
            self.assertEqual(profiles.config_status("git"), "linked")
        preview = self.log.read_text().splitlines()
        self.assertEqual(set(preview) - {"-n", "-v"}, set(applied) - {"--restow"})
        self.assertIn("--no-folding", preview)
        self.assertIn(r"--ignore=(^|/)identity-(personal|work)\.gitconfig$", preview)
        self.assertIn("--ignore=(^|/)allowed_signers$", preview)

    def test_preview_reports_actual_conflict_target(self):
        stow = self.bin / "stow"
        stow.write_text("#!/bin/sh\necho 'WARNING! stowing git would cause conflicts:' >&2\n"
                        "echo 'cannot stow git/.gitconfig over existing target .gitconfig' >&2\nexit 1\n")
        with patch.dict(os.environ, self.env):
            status = profiles.config_status("git")
        self.assertIn("existing target .gitconfig", status)
        self.assertNotIn("WARNING!", status)

    def test_herdr_is_guest_only_and_never_linked_on_macos(self):
        result = self.run_stow("herdr", ok=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Lima guest only", result.stderr)
        self.assertFalse(self.log.exists())

    def test_git_only_does_not_create_ssh_or_zsh(self):
        self.run_stow("git")
        self.assertTrue((self.home / ".config").is_dir())
        self.assertFalse((self.home / ".ssh").exists())
        self.assertFalse((self.home / ".config/zsh").exists())
        self.assertEqual(self.log.read_text().splitlines()[-1], "git")

    def test_git_only_preserves_existing_unrelated_paths(self):
        ssh = self.home / ".ssh"
        ssh.mkdir(mode=0o755)
        local = ssh / "config.local"
        local.write_text("ssh-local")
        zsh = self.home / ".config/zsh"
        zsh.mkdir(parents=True)
        env = zsh / "env.local.zsh"
        env.write_text("zsh-local")
        before = local.stat().st_mtime_ns
        self.run_stow("git")
        self.assertEqual(stat.S_IMODE(ssh.stat().st_mode), 0o755)
        self.assertEqual(local.stat().st_mtime_ns, before)
        self.assertEqual(local.read_text(), "ssh-local")
        self.assertEqual(env.read_text(), "zsh-local")

    def test_zsh_uses_account_record_not_inherited_shell(self):
        self.run_stow("zsh")
        env = self.home / ".config/zsh/env.local.zsh"
        self.assertTrue(env.exists())
        env.write_text("local customization")
        self.run_stow("zsh")
        self.assertEqual(env.read_text(), "local customization")
        self.assertFalse((self.home / ".ssh").exists())

    def test_non_zsh_and_unknown_skip_only_zsh(self):
        for shell in ("/bin/bash", "unknown"):
            result = self.run_stow("zsh git", shell=shell)
            self.assertIn("skipping Zsh setup", result.stdout + result.stderr)
            self.assertFalse((self.home / ".config/zsh").exists())
            self.assertEqual(self.log.read_text().splitlines()[-1], "git")
            self.assertNotIn("zsh", self.log.read_text().splitlines())
            # The separate shortcut installer must not write/download for a non-Zsh account.
            result = subprocess.run(["bash", "scripts/install_fzf_git.sh"], cwd=ROOT,
                                    env={**self.env, "LOGIN_SHELL": shell, "XDG_DATA_HOME": str(self.home / "data")},
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((self.home / "data").exists())

    def test_ssh_only_uses_stow_and_preserves_local_file(self):
        self.run_stow("ssh")
        ssh = self.home / ".ssh"
        self.assertEqual(stat.S_IMODE(ssh.stat().st_mode), 0o700)
        local = ssh / "config.local"
        local.write_text("my overrides")
        before = local.stat().st_mtime_ns
        self.run_stow("ssh")
        self.assertEqual(local.read_text(), "my overrides")
        self.assertEqual(local.stat().st_mtime_ns, before)
        self.assertFalse((self.home / ".config").exists())
        self.assertEqual(self.log.read_text().splitlines()[-1], "ssh")
        self.assertIn("--no-folding", self.log.read_text())

    def test_empty_unknown_and_all_skipped_do_not_prepare_anything(self):
        self.run_stow("")
        self.run_stow("zsh", shell="/bin/bash")
        self.run_stow("git bogus", ok=False)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse(self.log.exists())

    def test_existing_ssh_config_is_a_stow_conflict_and_never_moved(self):
        ssh = self.home / ".ssh"
        ssh.mkdir(mode=0o700)
        (ssh / "config").write_text("Host mine\n")
        stow = self.bin / "stow"
        stow.write_text("#!/bin/sh\necho 'conflict' >&2\nexit 1\n")
        result = self.run_stow("ssh", ok=False)
        self.assertEqual((ssh / "config").read_text(), "Host mine\n")
        self.assertEqual(list(ssh.glob("config.pre-stow.*")), [])
        self.assertTrue((ssh / "config.local").exists())
        self.assertIn("existing files were not replaced", result.stderr)

    def test_existing_ssh_config_is_left_alone_when_stow_succeeds_elsewhere(self):
        ssh = self.home / ".ssh"
        ssh.mkdir(mode=0o700)
        (ssh / "config").write_text("Host mine\n")
        self.run_stow("ssh")
        self.assertEqual((ssh / "config").read_text(), "Host mine\n")
        self.assertEqual(list(ssh.glob("config.pre-stow.*")), [])

@unittest.skipUnless(shutil.which("stow"), "real GNU Stow not installed")
class RealStowMigrationTests(unittest.TestCase):
    def test_fresh_repeat_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            checkout = Path(tmp) / "checkout"
            for package in ("git", "ssh"):
                shutil.copytree(ROOT / "stow" / package, checkout / "stow" / package)
            (checkout / "scripts").mkdir()
            for script in ("stow_dotfiles.sh", "login_shell.sh"):
                shutil.copy2(ROOT / "scripts" / script, checkout / "scripts" / script)
            # A legacy folded Stow directory could have generated local files
            # in the source; these must never be linked into another home.
            source = checkout / "stow/git/.config/git"
            (source / "identity-personal.gitconfig").write_text("fixture")
            (source / "allowed_signers").write_text("fixture")
            env = {**os.environ, "HOME": str(home), "PACKAGES": "git ssh"}
            def stow():
                return subprocess.run(["bash", str(checkout / "scripts/stow_dotfiles.sh")],
                                      cwd=checkout, env=env, capture_output=True, text=True)
            result = stow()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            with patch.object(profiles, "ROOT", checkout), patch.dict(os.environ, env):
                self.assertEqual(profiles.config_status("git"), "linked")
            self.assertFalse((home / ".config/git").is_symlink())
            self.assertFalse((home / ".config/git/identity-personal.gitconfig").exists())
            self.assertFalse((home / ".config/git/allowed_signers").exists())
            self.assertFalse((home / ".ssh").is_symlink())
            self.assertTrue((home / ".gitconfig").is_symlink())
            self.assertTrue((home / ".ssh/config").is_symlink())
            key = home / ".ssh/id_test"
            key.write_text("keep")
            local = home / ".ssh/config.local"
            local.write_text("Host custom\n  HostName example.test\n")
            identity = home / ".config/git/identity-personal.gitconfig"
            signers = home / ".config/git/allowed_signers"
            identity.write_text("local identity")
            signers.write_text("local signers")
            result = stow()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(key.read_text(), "keep")
            self.assertIn("Host custom", local.read_text())
            self.assertFalse(identity.is_symlink())
            self.assertFalse(signers.is_symlink())
            self.assertEqual(identity.read_text(), "local identity")
            self.assertEqual(signers.read_text(), "local signers")
            self.assertEqual((source / "identity-personal.gitconfig").read_text(), "fixture")
            self.assertEqual((source / "allowed_signers").read_text(), "fixture")
            with patch.object(profiles, "ROOT", checkout), patch.dict(os.environ, env):
                self.assertEqual(profiles.config_status("git"), "linked")
            self.assertEqual(identity.read_text(), "local identity")
            self.assertEqual(signers.read_text(), "local signers")
            config = home / ".ssh/config"
            config.unlink()
            config.write_text("Host old\n")
            result = stow()
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(config.read_text(), "Host old\n")
            self.assertEqual(key.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
