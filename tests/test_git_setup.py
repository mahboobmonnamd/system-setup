"""Regression tests for the one-command Mac Git/SSH setup."""
import os
from pathlib import Path
import subprocess
import shutil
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
            "stow": 'echo "$*" >> "$STOW_LOG"; for a in "$@"; do case "$a" in '
                    'git) mkdir -p "$HOME/.config/git"; ln -s "$REPO_ROOT/stow/git/.gitconfig" "$HOME/.gitconfig" || exit 1; '
                    'for f in common.gitconfig ignore template; do ln -s "$REPO_ROOT/stow/git/.config/git/$f" "$HOME/.config/git/$f"; done ;; '
                    'ssh) mkdir -p "$HOME/.ssh"; ln -s "$REPO_ROOT/stow/ssh/.ssh/config" "$HOME/.ssh/config" ;; esac; done',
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

        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        config = self.home / ".ssh/config"
        self.assertTrue(config.is_symlink())
        self.assertIn("IdentityFile ~/.ssh/id_ed25519_personal", config.read_text())
        self.assertEqual(list((self.home / ".ssh").glob("config.pre-stow.*")), [])
        self.assertIn("--apple-use-keychain", self.ssh_add_log.read_text())
        self.assertTrue((self.home / ".ssh/config.local").exists())
        self.assertIn("ssh -T git@github.com", result.stdout + result.stderr)
        log = Path(self.env["STOW_LOG"]).read_text()
        self.assertIn("--restow git", log)
        self.assertIn("--restow ssh", log)

    def test_existing_ssh_config_is_kept_and_requested_setup_reports_failure(self):
        self.install_existing_personal_key()
        config = self.home / ".ssh/config"
        config.write_text("Host local-machine\n  HostName example.test\n", encoding="utf-8")

        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(config.is_symlink())
        self.assertIn("Host local-machine", config.read_text())
        self.assertEqual(list((self.home / ".ssh").glob("config.pre-stow.*")), [])
        self.assertIn("Your ~/.ssh/config is kept", result.stderr)
        self.assertFalse((self.home / ".config/git/identity-personal.gitconfig").exists())
        self.assertNotIn("Local Git identity configured", result.stdout)

    def test_minimal_setup_activates_git_identity_without_developer_tools(self):
        self.install_existing_personal_key()
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("personal identity verified: mahboob@example.com (signing on", result.stdout)
        self.assertNotIn("delta", (self.home / ".gitconfig").read_text().split("[include]")[0])
        check = subprocess.run(["bash", str(ROOT / "scripts/git_setup.sh"), "--check", "personal"],
                               cwd=ROOT, env=self.env, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_check_detects_identity_that_never_loads_and_unconfigured_state(self):
        before = subprocess.run(["bash", str(ROOT / "scripts/git_setup.sh"), "--check", "personal"],
                                cwd=ROOT, env=self.env, capture_output=True, text=True)
        self.assertEqual(before.returncode, 3)  # not set up is distinct from verified (0) and broken (1)
        self.assertIn("not set up yet", before.stderr)
        identity = self.home / ".config/git/identity-personal.gitconfig"
        identity.parent.mkdir(parents=True)
        identity.write_text("[user]\n\temail = a@example.com\n[commit]\n\tgpgsign = true\n")
        broken = subprocess.run(["bash", str(ROOT / "scripts/git_setup.sh"), "--check", "personal"],
                                cwd=ROOT, env=self.env, capture_output=True, text=True)
        self.assertEqual(broken.returncode, 1)
        self.assertIn("not active", broken.stderr)

    def check(self, *extra_env):
        return subprocess.run(["bash", str(ROOT / "scripts/git_setup.sh"), "--check", "personal"], cwd=ROOT,
                              env={**self.env, **dict(extra_env)}, capture_output=True, text=True)

    def test_check_verifies_the_effective_signing_and_ssh_selection(self):
        self.install_existing_personal_key()
        self.assertEqual(self.run_setup().returncode, 0)
        self.assertEqual(self.check().returncode, 0)
        signers = self.home / ".config/git/allowed_signers"
        original = signers.read_text()
        signers.write_text("")
        self.assertIn("allowed_signers", self.check().stderr)
        self.assertEqual(self.check().returncode, 1)
        signers.write_text(original)
        # A curated SSH config that no longer selects the key is reported.
        stow_config = ROOT / "stow/ssh/.ssh/config"
        broken_copy = self.home / "broken-ssh-config"
        broken_copy.write_text(stow_config.read_text().replace("id_ed25519_personal", "other"))
        fake_repo = self.home / "repo/stow/ssh/.ssh"
        fake_repo.mkdir(parents=True)
        (fake_repo / "config").write_text(broken_copy.read_text())
        ssh_config = self.home / ".ssh/config"
        ssh_config.unlink()
        ssh_config.symlink_to(fake_repo / "config")
        broken = self.check()
        self.assertEqual(broken.returncode, 1)
        self.assertIn("SSH config does not select", broken.stderr)
        # Your own SSH config: personal repos still select the key through core.sshCommand.
        ssh_config.unlink()
        ssh_config.write_text("Host github.com\n  IdentityFile ~/.ssh/other\n")
        self.assertEqual(self.check().returncode, 1)
        self.assertEqual(self.check(("GIT_SETUP_CONFIGS", "git")).returncode, 0)

    def test_clean_home_without_ssh_directory_generates_the_key(self):
        # ssh-keygen does not create ~/.ssh; setup must, with private permissions.
        keygen = self.bin / "ssh-keygen"
        keygen.write_text('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -f ] && f="$2"; shift; done\n'
                          '[ -d "$(dirname "$f")" ] || { echo "No such directory" >&2; exit 1; }\n'
                          'echo private > "$f"; echo "ssh-ed25519 AAAATEST fixture@mac" > "$f.pub"\n')
        keygen.chmod(0o700)
        self.assertFalse((self.home / ".ssh").exists())
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(oct((self.home / ".ssh").stat().st_mode & 0o777), "0o700")
        self.assertTrue((self.home / ".ssh/id_ed25519_personal.pub").exists())

    def fake_gh(self, add_status=0, add_output=""):
        gh = self.bin / "gh"
        log = self.home.parent / "gh.log"
        gh.write_text("#!/bin/sh\n"
                      f'echo "$*" >> "{log}"\n'
                      'case "$1 $2" in\n'
                      '  "auth status") exit 0 ;;\n'
                      '  "api user") echo octo ;;\n'
                      f'  "ssh-key add") echo "{add_output}"; exit {add_status} ;;\n'
                      'esac\n')
        gh.chmod(0o700)
        return log

    def test_new_key_is_labelled_with_the_email(self):
        keygen = self.bin / "ssh-keygen"
        args = self.home.parent / "keygen.args"
        keygen.write_text(f'#!/bin/sh\necho "$*" > "{args}"\n'
                          'while [ $# -gt 0 ]; do [ "$1" = -f ] && f="$2"; shift; done\n'
                          'echo private > "$f"; echo "ssh-ed25519 AAAATEST fixture@mac" > "$f.pub"\n')
        keygen.chmod(0o700)
        self.assertEqual(self.run_setup().returncode, 0)
        self.assertIn("-C mahboob@example.com", args.read_text())

    def test_signed_in_gh_adds_authentication_and_signing_keys(self):
        self.install_existing_personal_key()
        log = self.fake_gh()
        result = self.run_setup(input_lines=["Mahboob", "mahboob@example.com", "Y", "", ""])  # Enter = default yes
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = log.read_text()
        self.assertIn("--type authentication", calls)
        self.assertIn("--type signing", calls)
        self.assertIn("GitHub account octo", result.stderr)
        self.assertIn("added to GitHub", result.stdout + result.stderr)

    def test_work_key_is_not_added_to_gh_without_a_yes(self):
        self.install_existing_personal_key("work")
        log = self.fake_gh()
        result = self.run_setup("work", ["Mahboob", "m@work.example", "Y", ""])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("ssh-key add", log.read_text())
        self.assertIn("settings/ssh/new", result.stdout + result.stderr)

    def test_key_on_another_github_account_falls_back_to_manual_steps(self):
        # gh succeeds for a key already on the signed-in account; "already in use" means another account.
        self.install_existing_personal_key()
        self.fake_gh(add_status=1, add_output="key is already in use")
        result = self.run_setup(input_lines=["Mahboob", "mahboob@example.com", "Y", "y", ""])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        out = result.stdout + result.stderr
        self.assertIn("another account may have it", out)
        self.assertIn("settings/ssh/new", out)
        self.assertNotIn("added to GitHub", out)

    def test_work_identity_with_own_ssh_config_is_not_reported_verified(self):
        # The github.com-work alias exists only through SSH config; keeping the user's file must not pass.
        self.install_existing_personal_key("work")
        (self.home / ".ssh/config").write_text("Host example\n  HostName example.com\n")
        result = self.run_setup("work", ["Mahboob", "m@work.example", "Y", ""])
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        self.assertIn("Host github.com-work", out)
        self.assertNotIn("work identity verified", out)
        self.assertTrue((self.home / ".ssh/config").is_file() and not (self.home / ".ssh/config").is_symlink())
        check = subprocess.run(["bash", str(ROOT / "scripts/git_setup.sh"), "--check", "work"], cwd=ROOT,
                               env={**self.env, "GIT_SETUP_CONFIGS": "git"}, capture_output=True, text=True)
        self.assertEqual(check.returncode, 3)

    def test_personal_identity_with_own_ssh_config_verifies_consistently(self):
        self.install_existing_personal_key()
        (self.home / ".ssh/config").write_text("Host example\n  HostName example.com\n")
        self.env["GIT_SETUP_CONFIGS"] = "git"
        self.assertEqual(self.run_setup().returncode, 0)
        self.assertEqual(self.check(("GIT_SETUP_CONFIGS", "git ssh")).returncode, 1)
        self.assertEqual(self.check(("GIT_SETUP_CONFIGS", "git")).returncode, 0)

    def test_key_path_with_spaces_is_quoted_for_git_and_verified(self):
        self.install_existing_personal_key()
        self.assertIn(" ", str(self.home))
        self.assertEqual(self.run_setup().returncode, 0)
        command = subprocess.run(["git", "config", "-f", str(self.home / ".config/git/identity-personal.gitconfig"),
                                  "core.sshCommand"], capture_output=True, text=True).stdout.strip()
        self.assertIn('"' + str(self.home / ".ssh/id_ed25519_personal") + '"', command)
        self.assertEqual(self.check().returncode, 0)

    def test_managed_ssh_config_parses_where_usekeychain_is_unknown(self):
        text = (ROOT / "stow/ssh/.ssh/config").read_text()
        self.assertLess(text.index("IgnoreUnknown UseKeychain"), text.index("UseKeychain yes"))
        result = subprocess.run(["ssh", "-F", str(ROOT / "stow/ssh/.ssh/config"), "-G", "github.com"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_whoami_requires_identity_and_supports_explicit_ssh_url(self):
        self.install_existing_personal_key()
        self.assertEqual(self.run_setup().returncode, 0)
        repo = self.home / "project"
        subprocess.run(["git", "init", "-q", str(repo)], env=self.env, check=True)
        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], env={**self.env, "GIT_CONFIG_NOSYSTEM": "1"},
                                  text=True, capture_output=True)
        self.assertNotEqual(git("whoami").returncode, 0)
        self.assertEqual(git("remote", "add", "origin", "ssh://git@github.com/owner/project.git").returncode, 0)
        self.assertIn("mahboob@example.com", git("whoami").stdout)
        self.assertEqual(git("remote", "set-url", "origin", "https://github.com/owner/project.git").returncode, 0)
        self.assertNotEqual(git("whoami").returncode, 0)

    def test_incomplete_key_pair_is_not_replaced(self):
        self.install_existing_personal_key()
        key = self.home / ".ssh/id_ed25519_personal"
        key.unlink()
        pub = key.with_suffix(".pub")
        original = pub.read_text()
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(key.exists())
        self.assertEqual(pub.read_text(), original)

    def test_missing_prerequisites_stop_before_any_change(self):
        (self.bin / "stow").unlink()
        for name in ("bash", "dirname", "git", "ssh-keygen", "ssh", "make"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.env["PATH"] = str(self.bin)
        result = self.run_setup()
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing prerequisite: stow", result.stderr)
        self.assertFalse((self.home / ".config/git").exists())

    def test_excluded_configuration_is_not_linked_by_setup(self):
        self.install_existing_personal_key()
        self.env["GIT_SETUP_CONFIGS"] = "git"
        self.assertEqual(self.run_setup().returncode, 0)
        self.assertIn("--restow git", Path(self.env["STOW_LOG"]).read_text())
        self.assertNotIn("ssh", Path(self.env["STOW_LOG"]).read_text().split("--restow")[-1])

    def test_stow_conflict_stops_before_git_identity_or_keychain_changes(self):
        self.install_existing_personal_key()
        external = self.home.parent / "external-gitconfig"
        external.write_text("[user]\n\tname = keep-me\n", encoding="utf-8")
        (self.home / ".gitconfig").symlink_to(external)

        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("config setup failed", result.stderr)
        self.assertFalse((self.home / ".config/git/identity-personal.gitconfig").exists())
        self.assertFalse(self.ssh_add_log.exists())
        self.assertEqual(external.read_text(), "[user]\n\tname = keep-me\n")


if __name__ == "__main__":
    unittest.main()
