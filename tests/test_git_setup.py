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
            "pbcopy": 'cat >/dev/null; echo copy >> "$SIDE_EFFECT_LOG"',
            "open": 'echo open >> "$SIDE_EFFECT_LOG"',
            "stow": 'link() { if [ -L "$2" ] && [ "$(readlink "$2")" = "$1" ]; then return 0; fi; ln -s "$1" "$2"; }; echo "$*" >> "$STOW_LOG"; for a in "$@"; do case "$a" in '
                    'git) mkdir -p "$HOME/.config/git"; link "$REPO_ROOT/stow/git/.gitconfig" "$HOME/.gitconfig" || exit 1; '
                    'for f in common.gitconfig ignore template; do link "$REPO_ROOT/stow/git/.config/git/$f" "$HOME/.config/git/$f"; done ;; '
                    'ssh) mkdir -p "$HOME/.ssh"; link "$REPO_ROOT/stow/ssh/.ssh/config" "$HOME/.ssh/config" ;; esac; done',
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
            "SIDE_EFFECT_LOG": str(base / "side-effects.log"),
            "SSH_AUTH_SOCK": "",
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

    def run_setup(self, profile="personal", input_lines=None, mode=None):
        return subprocess.run(
            ["bash", str(ROOT / "scripts/git_setup.sh"), *([mode] if mode else []), profile],
            cwd=ROOT,
            env=self.env,
            input=chr(10).join(["Test User", "test@example.com", "Y", ""] if input_lines is None else input_lines),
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
        self.assertFalse(self.ssh_add_log.exists())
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
        self.assertIn("personal identity verified: test@example.com (signing on", result.stdout)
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

    def fake_gh(self, add_status=0, add_output="", auth=False, signing=False, list_status=0):
        gh = self.bin / "gh"
        log = self.home.parent / "gh.log"
        gh.write_text("#!/bin/sh\n"
                      f'echo "$*" >> "{log}"\n'
                      'case "$1 $2" in\n'
                      '  "auth status") exit 0 ;;\n'
                      '  "api user") echo octo ;;\n'
                      f'  "api user/keys") echo "{ "ssh-ed25519 AAAATEST different" if auth else "" }"; exit {list_status} ;;\n'
                      f'  "api user/ssh_signing_keys") echo "{ "ssh-ed25519 AAAATEST different" if signing else "" }"; exit {list_status} ;;\n'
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
        self.assertIn("-C test@example.com", args.read_text())

    def test_repeat_is_read_only_and_does_not_prompt(self):
        self.install_existing_personal_key()
        log = self.fake_gh()
        self.assertEqual(self.run_setup().returncode, 0)
        files = [p for p in self.home.rglob("*") if p.is_file()]
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in files}
        stow_log = Path(self.env["STOW_LOG"]).read_bytes()
        result = self.run_setup(input_lines=[])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("already configured", result.stdout)
        self.assertNotIn("Name for", result.stderr)
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in files})
        self.assertEqual(stow_log, Path(self.env["STOW_LOG"]).read_bytes())
        self.assertFalse(log.exists())
        self.assertFalse(self.ssh_add_log.exists())
        self.assertFalse(Path(self.env["SIDE_EFFECT_LOG"]).exists())

    def test_verification_isolated_from_caller_git_environment(self):
        self.install_existing_personal_key()
        self.assertEqual(self.run_setup().returncode, 0)
        caller = self.home / "caller"
        caller.mkdir()
        subprocess.run(["git", "init", "-q", str(caller)], check=True)
        config = caller / ".git/config"
        before = config.read_bytes()
        self.env.update(GIT_DIR=str(caller / ".git"), GIT_WORK_TREE=str(caller))
        result = self.run_setup(input_lines=[])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("already configured", result.stdout)
        self.assertEqual(before, config.read_bytes())

    def test_repair_reuses_saved_identity_and_key_without_prompts(self):
        self.install_existing_personal_key()
        log = self.fake_gh()
        self.assertEqual(self.run_setup().returncode, 0)
        key = self.home / ".ssh/id_ed25519_personal"
        before = key.read_bytes(), key.stat().st_mtime_ns
        (self.home / ".config/git/allowed_signers").write_text("")
        result = self.run_setup(input_lines=[])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("reusing saved", result.stdout)
        self.assertNotIn("Name for", result.stderr)
        self.assertEqual(before, (key.read_bytes(), key.stat().st_mtime_ns))
        self.assertFalse(log.exists())
        self.assertFalse(self.ssh_add_log.exists())
        self.assertFalse(Path(self.env["SIDE_EFFECT_LOG"]).exists())

    def test_missing_identity_field_only_asks_for_that_field(self):
        self.install_existing_personal_key()
        self.assertEqual(self.run_setup().returncode, 0)
        identity = self.home / ".config/git/identity-personal.gitconfig"
        subprocess.run(["git", "config", "-f", str(identity), "--unset", "user.email"], check=True)
        result = self.run_setup(input_lines=["test@example.com", "Y", ""])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("Name for", result.stderr)
        self.assertIn("Email for personal", result.stderr)
        self.assertEqual(self.check().returncode, 0)

    def test_explicit_edit_preserves_key_and_never_registers(self):
        self.install_existing_personal_key()
        log = self.fake_gh()
        self.assertEqual(self.run_setup().returncode, 0)
        key = self.home / ".ssh/id_ed25519_personal"
        before = key.read_bytes(), key.stat().st_mtime_ns
        result = self.run_setup(input_lines=["New Name", "new@example.com", "Y", ""], mode="--edit")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Name for personal", result.stderr)
        self.assertIn("new@example.com", result.stdout)
        self.assertEqual(before, (key.read_bytes(), key.stat().st_mtime_ns))
        self.assertFalse(log.exists())

    def test_incomplete_pair_refused_without_prompt_or_overwrite(self):
        self.install_existing_personal_key()
        key = self.home / ".ssh/id_ed25519_personal"
        before = key.read_bytes()
        key.with_suffix(".pub").unlink()
        result = self.run_setup(input_lines=[])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Incomplete", result.stderr)
        self.assertNotIn("Name for", result.stderr)
        self.assertEqual(before, key.read_bytes())

    def test_explicit_gh_registration_requires_yes(self):
        self.install_existing_personal_key()
        log = self.fake_gh()
        self.assertEqual(self.run_setup().returncode, 0)
        self.assertFalse(log.exists())
        result = self.run_setup(input_lines=["yes", ""], mode="--register")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("--type authentication", log.read_text())
        self.assertIn("--type signing", log.read_text())
        self.assertIn("GitHub account octo", result.stderr)
        self.assertFalse(Path(self.env["SIDE_EFFECT_LOG"]).exists())

    def test_registered_key_skips_all_registration_actions(self):
        self.install_existing_personal_key()
        log = self.fake_gh(auth=True, signing=True)
        self.assertEqual(self.run_setup().returncode, 0)
        result = self.run_setup(input_lines=[], mode="--register")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("already registered", result.stdout)
        self.assertNotIn("ssh-key add", log.read_text())
        self.assertNotIn("[y/N]", result.stderr)
        self.assertFalse(Path(self.env["SIDE_EFFECT_LOG"]).exists())

    def test_only_missing_registration_added(self):
        self.install_existing_personal_key()
        log = self.fake_gh(auth=True)
        self.assertEqual(self.run_setup().returncode, 0)
        result = self.run_setup(input_lines=["yes", ""], mode="--register")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("--type signing", log.read_text())
        self.assertNotIn("--type authentication", log.read_text())

    def test_registration_unknown_and_default_no_have_no_side_effects(self):
        self.install_existing_personal_key("work")
        log = self.fake_gh(list_status=1)
        self.assertEqual(self.run_setup("work").returncode, 0)
        result = self.run_setup("work", ["", "", "", ""], mode="--register")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("ssh-key add", log.read_text())
        self.assertIn("status unknown", result.stderr)
        self.assertIn("settings/keys", result.stdout)
        self.assertFalse(Path(self.env["SIDE_EFFECT_LOG"]).exists())

    def test_manual_copy_and_browser_have_independent_consent(self):
        self.install_existing_personal_key()
        self.fake_gh(add_status=1, add_output="key is already in use")
        self.assertEqual(self.run_setup().returncode, 0)
        result = self.run_setup(input_lines=["yes", "yes", "no", ""], mode="--register")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("another account may have it", result.stderr)
        log = Path(self.env["SIDE_EFFECT_LOG"])
        self.assertEqual(log.read_text().splitlines(), ["copy"])
        result = self.run_setup(input_lines=["no", "no", "yes", ""], mode="--register")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(log.read_text().splitlines(), ["copy", "open"])

    def test_work_identity_with_own_ssh_config_is_not_reported_verified(self):
        # The github.com-work alias exists only through SSH config; keeping the user's file must not pass.
        self.install_existing_personal_key("work")
        (self.home / ".ssh/config").write_text("Host example\n  HostName example.com\n")
        result = self.run_setup("work", ["Test User", "m@work.example", "Y", ""])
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
        self.assertIn("test@example.com", git("whoami").stdout)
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
