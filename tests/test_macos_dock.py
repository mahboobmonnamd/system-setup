"""Preference preview, backup preflight, and persona Dock selection fixtures."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/macos.sh"
ALL_GROUPS = "appearance finder text keyboard dock trackpad screenshots saving animations apps battery"


class SettingsPlanTests(unittest.TestCase):
    def plan(self, **options):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", **options}
            result = subprocess.run(["bash", str(SCRIPT), "--plan"], env=env,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(list(home.iterdir()), [], "Preview must never write settings or files.")
            return result

    def test_developer_preview_enables_known_productivity_preferences(self):
        r = self.plan()
        self.assertEqual(r.returncode, 0, r.stderr)
        for item in ("AppleShowAllExtensions -bool true", "FXEnableExtensionChangeWarning -bool true",
                     "ShowPathbar -bool true", "NSAutomaticQuoteSubstitutionEnabled -bool false",
                     "NSAutomaticDashSubstitutionEnabled -bool false", "mru-spaces -bool false",
                     "show-recents -bool false", "screencapture target -string clipboard",
                     "AppleInterfaceStyleSwitchesAutomatically -bool false", "AppleInterfaceStyle (if present)",
                     "AppleReduceDesktopTinting -bool true", "ApplePressAndHoldEnabled -bool false",
                     "KeyRepeat -int 2", "InitialKeyRepeat -int 15", "TrackpadThreeFingerDrag -bool true",
                     "NewWindowTarget -string PfLo", "NewWindowTargetPath -string file://",
                     "DSDontWriteNetworkStores -bool true", "DSDontWriteUSBStores -bool true",
                     "ShowMountedServersOnDesktop -bool true", "tilesize -int 56",
                     "orientation -string bottom", "autohide -bool false", "showhidden -bool true",
                     "minimize-to-application -bool true", "autohide-time-modifier -float 0.4",
                     "screencapture location", "disable-shadow -bool true",
                     "NSNavPanelExpandedStateForSaveMode -bool true", "NSDocumentSaveNewDocumentsToCloud -bool false",
                     "NSWindowResizeTime -float 0.001", "SortColumn -string CPUUsage", "ShowPercent -string YES"):
            self.assertIn(item, r.stdout)
        # Curated Dock is on by default; it pins only apps that exist on this machine (none on Linux runners).
        self.assertTrue("==> Curated Dock" in r.stdout or "No known app paths present" in r.stdout)
        self.assertIn("killall Dock", r.stdout)  # RELOAD_UI is on by default
        for key in ("defaults -currentHost", "disableHotPlug", "osascript", "chflags"):
            self.assertNotIn(key, r.stdout)
        self.assertIn("No security, network, login, account or privacy controls are changed", r.stdout)

    def curated(self, marker=False, **options):
        """Whether a preview selects the curated Dock (it prints one of two messages when it does)."""
        with tempfile.TemporaryDirectory() as tmp:
            marker_file = Path(tmp) / ".local/state/system-setup/macos/curated-dock-applied"
            if marker:
                marker_file.parent.mkdir(parents=True)
                marker_file.touch()
            env = {"HOME": tmp, "PATH": "/usr/bin:/bin", **options}
            r = subprocess.run(["bash", str(SCRIPT), "--plan"], env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(marker_file.exists(), marker, "Preview must never write the marker.")
            return "==> Curated Dock" in r.stdout or "No known app paths present" in r.stdout

    def test_curated_dock_applies_once_and_not_on_work_macs(self):
        self.assertTrue(self.curated())
        self.assertFalse(self.curated(marker=True))
        self.assertFalse(self.curated(PROFILE="work"))
        self.assertTrue(self.curated(marker=True, CURATED_DOCK="1"))
        self.assertTrue(self.curated(PROFILE="work", CURATED_DOCK="1"))
        self.assertFalse(self.curated(CURATED_DOCK="0"))

    def test_basic_keeps_text_input_and_dock_preferences(self):
        r = self.plan(MACOS_SETTINGS="basic")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("AppleShowAllExtensions -bool true", r.stdout)
        self.assertNotIn("NSAutomaticQuoteSubstitutionEnabled", r.stdout)
        self.assertNotIn("defaults write com.apple.dock", r.stdout)
        self.assertNotIn("defaults write com.apple.screencapture", r.stdout)
        for key in ("AppleInterfaceStyleSwitchesAutomatically", "ApplePressAndHoldEnabled",
                    "defaults write com.apple.desktopservices", "TrackpadThreeFingerDrag",
                    "NSDocumentSaveNewDocumentsToCloud", "defaults write com.apple.ActivityMonitor",
                    "defaults write com.apple.menuextra.battery"):
            self.assertNotIn(key, r.stdout)

    def test_explicit_preferences_show_only_when_requested(self):
        r = self.plan(KEY_REPEAT="fast", TRACKPAD_GESTURES="1", SCREENSHOT_TARGET="file",
                      DOCK_SIZE="48", DOCK_POSITION="left", DOCK_AUTOHIDE="true", HOT_CORNERS="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        for key in ("ApplePressAndHoldEnabled -bool false", "TrackpadThreeFingerDrag -bool true",
                    "tilesize -int 48", "orientation -string left", "autohide -bool true",
                    "wvous-br-corner -int 4", "screencapture target -string file"):
            self.assertIn(key, r.stdout)

    def test_skip_settings_groups_overrides_even_opt_in_and_narrows_backups(self):
        r = self.plan(MACOS_SKIP="appearance dock text keyboard trackpad screenshots saving animations apps battery", CURATED_DOCK="1",
                      TRACKPAD_GESTURES="1", KEY_REPEAT="fast", SCREENSHOT_TARGET="file", RELOAD_UI="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Back up these preference domains before apply: NSGlobalDomain com.apple.finder com.apple.desktopservices\n", r.stdout)
        for key in ("defaults write com.apple.dock", "NSAutomatic", "AppleKeyboardUIMode",
                    "ApplePressAndHoldEnabled", "TrackpadThreeFingerDrag", "defaults write com.apple.screencapture", "killall Dock"):
            self.assertNotIn(key, r.stdout)
        self.assertIn("killall Finder", r.stdout)
        r = self.plan(MACOS_SKIP=ALL_GROUPS)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("No preference domains selected", r.stdout)
        self.assertNotIn("defaults write", r.stdout)

    def test_clipboard_can_preserve_file_destination(self):
        r = self.plan(SCREENSHOT_TARGET="clipboard", SCREENSHOT_FOLDER="preserve", SCREENSHOT_SHADOW="show")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("screencapture target -string clipboard", r.stdout)
        self.assertNotIn("screencapture location", r.stdout)
        self.assertNotIn("/Screenshots", r.stdout)
        self.assertIn("disable-shadow -bool false", r.stdout)

    def test_selective_preserve_overrides_original_defaults(self):
        r = self.plan(KEY_REPEAT="preserve", TRACKPAD_GESTURES="0", DOCK_SIZE="preserve",
                      DOCK_POSITION="preserve", DOCK_AUTOHIDE="preserve",
                      MACOS_SKIP="appearance saving animations apps battery")
        self.assertEqual(r.returncode, 0, r.stderr)
        for key in ("ApplePressAndHoldEnabled", "TrackpadThreeFingerDrag", "tilesize -int",
                    "orientation -string", "autohide -bool", "AppleInterfaceStyleSwitchesAutomatically",
                    "NSDocumentSaveNewDocumentsToCloud", "NSWindowResizeTime", "defaults write com.apple.ActivityMonitor",
                    "defaults write com.apple.menuextra.battery"):
            self.assertNotIn(key, r.stdout)
        for label in ("Appearance", "Key repeat", "Trackpad gestures", "Save dialogs", "Window animations",
                      "Activity Monitor and printing", "Battery percentage"):
            self.assertIn(f"{label}: preserved", r.stdout)

    def test_summary_and_explicit_preserve(self):
        r = self.plan(SCREENSHOT_TARGET="preserve")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("defaults write com.apple.screencapture", r.stdout)
        self.assertIn("Screenshot destination: preserved", r.stdout)
        r = self.plan(MACOS_SKIP="screenshots", SCREENSHOT_TARGET="file")
        self.assertIn("Screenshot destination: preserved", r.stdout)
        self.assertNotIn("defaults write com.apple.screencapture", r.stdout)
        r = self.plan()
        self.assertIn("Screenshot destination: clipboard", r.stdout)
        self.assertIn("Customize: docs/install.md#curated-macos-preferences", r.stdout)

    def test_invalid_dock_selection_fails_before_preference_changes(self):
        r = self.plan(CURATED_DOCK="1", SKIP="typo")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Unknown or ambiguous SKIP", r.stderr)
        self.assertNotIn("defaults write", r.stdout)

    def test_invalid_options_fail_before_plan_or_apply(self):
        for option in ({"DOCK_SIZE": "008"}, {"DOCK_SIZE": "999"}, {"RELOAD_UI": "yes"},
                       {"MACOS_SETTINGS": "unknown"}, {"SCREENSHOT_TARGET": "bad"}, {"SCREENSHOT_FOLDER": "bad"}, {"SCREENSHOT_SHADOW": "bad"}, {"MACOS_SKIP": "typo"}):
            with self.subTest(option=option):
                r = self.plan(**option)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("Invalid setting", r.stderr)
                self.assertNotIn("defaults write", r.stdout)


class CuratedDockTests(unittest.TestCase):
    def select(self, paths, **options):
        source = SCRIPT.read_text()
        block = source.split("# Curated Dock selection:", 1)[1].split("# End curated Dock selection", 1)[0]
        block = block[block.index("dock_paths=()"):]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for path in paths:
                (root / path.lstrip("/")).mkdir(parents=True)
            block = block.replace('"/System/', f'"{root}/System/')
            block = block.replace('"/Applications/', f'"{root}/Applications/')
            env = {"HOME": temp, "PATH": "/usr/bin:/bin", "PROFILE": "personal",
                   "PROFILES": "developer", "TOOLS": "",
                   **options}
            selected = subprocess.run(
                ["python3", "-B", str(ROOT / "scripts/profiles.py"), "dock-selection"],
                env=env, capture_output=True, text=True, check=True).stdout.strip()
            result = subprocess.run(
                ["bash", "-c", "set -euo pipefail\n" + block +
                 '\nselect_curated_dock\nif [[ -n ${dock_paths[0]:-} ]]; then printf "%s\\n" "${dock_paths[@]}"; fi'],
                env={**env, "dock_selection": selected}, capture_output=True, text=True, check=True)
            return result.stdout.replace(os.path.realpath(temp), "").replace(temp, "").splitlines()

    def test_default_persona_pins_terminal_and_browser_not_personal_services(self):
        paths = ["/System/Applications/Apps.app", "/System/Applications/Launchpad.app",
                 "/Applications/Safari.app", "/System/Applications/Safari.app", "/Applications/Seyal.app",
                 "/System/Applications/Utilities/Terminal.app", "/Applications/Visual Studio Code.app",
                 "/Applications/Brave Browser.app", "/Applications/Obsidian.app", "/Applications/OrbStack.app",
                 "/System/Applications/System Settings.app"]
        self.assertEqual(self.select(paths), [paths[0], paths[2], paths[5]])
        self.assertEqual(self.select(paths, TOOLS="seyal"), [paths[0], paths[2], paths[4]])
        self.assertEqual(self.select(paths, PROFILE="work", SKIP="neovim", TOOLS="vscode"),
                         [paths[0], paths[2], paths[5], paths[6]])

    def test_mobile_dock_only_includes_selected_installed_sdk_apps(self):
        paths = ["/Applications/Seyal.app", "/Applications/Xcode.app", "/Applications/Android Studio.app"]
        self.assertEqual(self.select(paths, PROFILES="mobile", TOOLS="seyal"), paths)
        self.assertEqual(self.select(paths, PROFILES="mobile", TOOLS="lima seyal"), paths)
        self.assertEqual(self.select(paths, PROFILES="mobile", TOOLS="seyal", SKIP="ios android"), paths[:1])
        self.assertEqual(self.select(paths, TOOLS="android seyal"), [paths[0], paths[2]])
        self.assertEqual(self.select(paths, PROFILES="mobile"), paths[1:])
        self.assertEqual(self.select(paths, TOOLS="seyal"), paths[:1])

    def test_symlinked_app_is_pinned_at_its_real_path(self):
        # macOS 27: /Applications/Safari.app is a symlink into the Safari cryptex.
        real = "/System/Cryptexes/App/System/Applications/Safari.app"
        source = SCRIPT.read_text()
        block = source.split("# Curated Dock selection:", 1)[1].split("# End curated Dock selection", 1)[0]
        block = block[block.index("dock_paths=()"):]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / real.lstrip("/")).mkdir(parents=True)
            (root / "Applications").mkdir()
            (root / "Applications/Safari.app").symlink_to(root / real.lstrip("/"))
            result = subprocess.run(["bash", "-c", "set -euo pipefail\n" + block +
                                     f'\nselect_first_app "{root}/Applications/Safari.app"\nprintf "%s" "${{dock_paths[0]}}"'],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout, os.path.realpath(root / real.lstrip("/")))

    def test_no_app_paths_selects_nothing(self):
        self.assertEqual(self.select([]), [])


class BackupTests(unittest.TestCase):
    def backup(self, behavior):
        source = SCRIPT.read_text()
        block = source.split("# Backup helper:", 1)[1].split("# End backup helper", 1)[0]
        block = block[block.index("backup_domain()"):]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = r'''
plutil() {
  [[ $BEHAVIOR != invalid-plist ]]
}
defaults() {
  case "$1" in
    read)
      case "$BEHAVIOR" in
        absent) echo "Domain fixture does not exist" >&2; return 1;;
        absent-macos27) echo "Error: Domain 'fixture' not found." >&2; return 1;;
        other-not-found) echo "Error: command not found" >&2; return 1;;
        denied) echo "permission denied" >&2; return 1;;
      esac;;
    export)
      if [[ $BEHAVIOR == export-failure ]]; then return 1; fi
      printf 'fixture backup' > "$3";;
    *) return 99;;
  esac
}
'''
            result = subprocess.run(["bash", "-c", "set -euo pipefail\nbackup=$HOME\n" + fake + block +
                                     "\nbackup_domain fixture\nprintf 'backup complete'"],
                                    env={"HOME": tmp, "PATH": "/usr/bin:/bin", "BEHAVIOR": behavior},
                                    capture_output=True, text=True)
            return result, {p.name: p.read_text() for p in root.iterdir()}

    def test_domain_backed_up_or_confirmed_absent(self):
        result, files = self.backup("present")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(files["fixture.plist"], "fixture backup")
        for case in ("absent", "absent-macos27"):
            result, files = self.backup(case)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(files["absent-domains.txt"], "fixture\n")

    def test_backup_failure_cannot_proceed_to_mutation(self):
        for case in ("denied", "other-not-found", "export-failure", "invalid-plist"):
            result, _ = self.backup(case)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("backup complete", result.stdout)
            self.assertIn("no preference writes attempted", result.stderr)


if __name__ == "__main__":
    unittest.main()
