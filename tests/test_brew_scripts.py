"""Fixtures for the Homebrew helpers and machine profiles, using a stand-in brew."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]

FAKE_BREW = r"""#!/bin/bash
printf '%s\n' "$*" >> "$FAKE_LOG"
printf '%s' "${HOMEBREW_NO_AUTO_UPDATE:-}" > "$FAKE_LOG.update"
case "$1 $2" in
  "bundle cleanup")
    # Homebrew uninstalls if an interactive caller answers its prompt.
    cat > "$FAKE_LOG.stdin"
    for argument in "$@"; do
      [[ $argument == --file=* ]] && cp "${argument#--file=}" "$FAKE_LOG.manifest"
    done
    printf '%b' "${FAKE_OUT:-}"
    printf '%b' "${FAKE_ERR:-}" >&2
    exit "${FAKE_STATUS:-0}" ;;
  "info --formula") [[ " ${FAKE_FORMULAE:-} " == *" $3 "* ]] ;;
  "info --cask") [[ " ${FAKE_CASKS:-} " == *" $3 "* ]] ;;
  *) exit "${FAKE_STATUS:-0}" ;;
esac
"""


class BrewFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.repo = base / "repo"
        shutil.copytree(ROOT / "scripts", self.repo / "scripts",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "brew", self.repo / "brew",
                        ignore=shutil.ignore_patterns("Brewfile.local"))
        shutil.copy(ROOT / "Makefile", self.repo / "Makefile")
        binary = base / "bin"
        binary.mkdir()
        (binary / "brew").write_text(FAKE_BREW)
        (binary / "brew").chmod(0o755)
        self.log = base / "brew.log"
        self.environment = {"PATH": f"{binary}:/usr/bin:/bin", "HOME": str(base),
                            "FAKE_LOG": str(self.log)}

    def run_command(self, *command, answer="", **fake):
        return subprocess.run(command, cwd=self.repo, env=self.environment | fake, input=answer,
                              capture_output=True, text=True, timeout=60)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []


class DriftCheckTests(BrewFixture):
    def check(self, profile="work", **kwargs):
        return self.run_command("bash", "scripts/brew_check.sh", PROFILE=profile, **kwargs)

    def test_homebrew_never_receives_an_answer_that_could_uninstall(self):
        result = self.check(answer="y\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(f"{self.log}.stdin").read_text(), "")
        self.assertFalse(any("--force" in call for call in self.calls()))
        self.assertEqual(Path(f"{self.log}.update").read_text(), "1")

    def test_untracked_packages_are_a_report_not_a_failure(self):
        result = self.check(FAKE_OUT="Would uninstall formulae:\\nripgrep\\n", FAKE_STATUS="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ripgrep", result.stdout)

    def test_homebrew_errors_are_not_reported_as_a_clean_result(self):
        for status in ("1", "2"):
            result = self.check(FAKE_ERR="Error: Invalid Brewfile\\n", FAKE_STATUS=status)
            self.assertEqual(result.returncode, int(status))
            self.assertIn("Invalid Brewfile", result.stderr)
            self.assertIn("did not complete", result.stderr)

    def test_missing_manifest_stops_the_check(self):
        (self.repo / "brew/Brewfile.shell").unlink()
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_only_the_chosen_profile_is_compared(self):
        (self.repo / "brew/Brewfile.local").write_text('brew "only-here"')
        self.assertEqual(self.check("personal").returncode, 0)
        manifest = Path(f"{self.log}.manifest").read_text()
        self.assertIn('cask "orbstack"', manifest)
        self.assertIn('brew "only-here"\n', manifest)
        self.assertNotIn("Company laptop only", manifest)
        self.assertIn('brew "lima"', manifest)
        self.assertIn('cask "utm"', manifest)
        self.assertIn('brew "kubernetes-cli"', manifest)


class AddTests(BrewFixture):
    def add(self, name, target="work", **fake):
        return self.run_command("bash", "scripts/brew_add.sh", name, target, **fake)

    def manifest(self, target="work"):
        return (self.repo / f"brew/Brewfile.{target}").read_text()

    def write(self, text, target="work"):
        (self.repo / f"brew/Brewfile.{target}").write_text(text)

    def test_commented_entry_is_not_mistaken_for_a_tracked_one(self):
        self.write('# cask "slack"          # follows the workspace\n  #cask "slack"\n')
        result = self.add("slack", FAKE_CASKS="slack")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(self.manifest(), r'(?m)^cask "slack"$')
        self.assertNotIn("already tracked", result.stdout)

    def test_active_entry_with_options_or_a_comment_is_not_duplicated(self):
        for line in ('cask "slack"   # chat\n', '  cask "slack", args: { appdir: "~/Applications" }\n'):
            self.write(line)
            result = self.add("slack", FAKE_CASKS="slack")
            self.assertIn("already tracked", result.stdout)
            self.assertEqual(self.manifest(), line)

    def test_formula_and_cask_of_one_name_are_tracked_separately(self):
        self.write('brew "tool"\n')
        self.add("tool", FAKE_CASKS="tool", CASK="1")
        self.assertEqual(self.manifest(), 'brew "tool"\ncask "tool"\n')

    def test_other_manifest_warning_ignores_commented_entries(self):
        self.write("")
        self.write('# cask "slack"\n', "personal")
        self.assertNotIn("also listed", self.add("slack", FAKE_CASKS="slack").stderr)
        self.write('cask "slack"\n', "personal")
        self.write("")
        self.assertIn("also listed in Brewfile.personal", self.add("slack", FAKE_CASKS="slack").stderr)

    def test_dev_vm_and_utm_are_valid_targets(self):
        for target in ("dev", "vm", "utm"):
            self.write("", target)
            result = self.add("tool", target, FAKE_FORMULAE="tool")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.manifest(target), 'brew "tool"\n')

    def test_failed_install_records_nothing(self):
        self.write("")
        result = self.add("slack", FAKE_CASKS="slack", FAKE_STATUS="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.manifest(), "")


class ProfileInstallTests(BrewFixture):
    def test_iac_tools_are_profile_specific(self):
        for profile, expected, excluded in (("personal", "opentofu", "terraform"),
                                            ("work", "hashicorp/tap/terraform", "opentofu")):
            active = [line.strip() for line in (self.repo / f"brew/Brewfile.{profile}").read_text().splitlines()
                      if line.strip().startswith("brew ")]
            self.assertTrue(any(line.startswith(f'brew "{expected}"') for line in active))
            self.assertFalse(any(line.split('"')[1].split('/')[-1] == excluded for line in active))
        common = (self.repo / "brew/Brewfile.dev").read_text()
        self.assertNotRegex(common, r'(?m)^brew "(?:opentofu|(?:hashicorp/tap/)?terraform)"')

    def test_each_profile_installs_only_its_own_manifest(self):
        for profile in ("work", "personal"):
            self.log.unlink(missing_ok=True)
            result = self.run_command("make", profile)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.calls(), [f"bundle --file=brew/Brewfile.{profile}"])

    def test_dev_vm_and_utm_install_only_their_manifest(self):
        # Exercise Make dispatch separately from native runtime provisioning.
        marker = self.repo / "runtime.log"
        (self.repo / "scripts/native_runtimes.sh").write_text('printf "%s\\n" "$1" >> runtime.log\n')
        for target in ("dev", "vm", "utm"):
            self.log.unlink(missing_ok=True)
            marker.unlink(missing_ok=True)
            self.assertEqual(self.run_command("make", target).returncode, 0)
            self.assertEqual(self.calls(), [f"bundle --file=brew/Brewfile.{target}"])
            if target == "dev":
                self.assertEqual(marker.read_text(), "install\n")
            else:
                self.assertFalse(marker.exists())
        # Run dev-check independently: the preceding VM case deliberately leaves no marker.
        result = self.run_command("make", "dev-check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(marker.read_text(), "check\n")

    def test_failed_install_fails_the_target(self):
        for target in ("work", "personal", "shell-tools", "dev", "vm", "utm"):
            self.assertNotEqual(self.run_command("make", target, FAKE_STATUS="1").returncode, 0)

    @unittest.skipUnless(shutil.which("ruby"), "Brewfiles are Ruby; no interpreter here")
    def test_every_manifest_parses_with_optional_entries_enabled(self):
        script = (
            'module MacOS; def self.version; :tahoe; end; end\n'
            'seen = []\n'
            'define_method = ->(n) { Object.send(:define_method, n) { |name, *_| seen << "#{n} #{name}" } }\n'
            '%w[brew cask tap mas].each { |n| define_method.call(n) }\n'
            'text = File.read(ARGV[0]).gsub(/^\\s*#\\s*(?=(?:brew|cask|tap|mas) ")/, "")\n'
            'eval(text)\n'
            'abort "duplicate: #{seen.tally.select { |_, c| c > 1 }.keys}" if seen.uniq != seen\n'
        )
        for manifest in sorted((ROOT / "brew").glob("Brewfile.*")):
            if manifest.name == "Brewfile.local":
                continue
            result = subprocess.run(["ruby", "-e", script, str(manifest)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, f"{manifest.name}: {result.stderr}")


if __name__ == "__main__":
    unittest.main()
