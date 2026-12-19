"""Exercise the curated Dock block with fake app bundles and defaults."""
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CuratedDockTests(unittest.TestCase):
    def run_dock(self, paths, enabled=True):
        script = (ROOT / "scripts/macos.sh").read_text()
        block = script.split("# Opt-in: replace pinned applications", 1)[1]
        block = block[block.index("if [["):block.index("# Opt-in: Shift")]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for path in paths:
                (root / path.lstrip("/")).mkdir(parents=True)
            block = block.replace('"/System/', f'"{root}/System/')
            block = block.replace('"/Applications/', f'"{root}/Applications/')
            result = subprocess.run(
                ["bash", "-c", "set -euo pipefail\n"
                 "defaults() { printf '%s\\n' \"$*\" >> \"$HOME/calls\"; }\n"
                 + block],
                env={"HOME": temp, "PATH": "/usr/bin:/bin",
                     "CURATED_DOCK": "1" if enabled else "0"},
                capture_output=True, text=True, check=True,
            )
            del result
            log = root / "calls"
            return log.read_text().replace(temp, "") if log.exists() else ""

    def test_curated_dock_keeps_requested_apps_without_duplicates(self):
        paths = [
            "/System/Applications/Apps.app",
            "/System/Applications/Launchpad.app",
            "/Applications/Safari.app",
            "/System/Applications/Safari.app",
            "/Applications/Seyal.app",
            "/Applications/Brave Browser.app",
            "/Applications/Obsidian.app",
            "/Applications/Bitwarden.app",
            "/Applications/OrbStack.app",
            "/System/Applications/System Settings.app",
        ]
        log = self.run_dock(paths)
        self.assertIn("export com.apple.dock", log)
        self.assertIn("persistent-apps -array\n", log)
        self.assertEqual(log.count("persistent-apps -array-add"), 5)
        for path in (paths[0], paths[2], *paths[4:7]):
            self.assertIn(path, log)
        for path in (paths[1], paths[3], *paths[7:]):
            self.assertNotIn(path, log)

    def test_fallbacks_and_opt_in(self):
        paths = [
            "/System/Applications/Launchpad.app",
            "/System/Volumes/Preboot/Cryptexes/App/System/Applications/Safari.app",
        ]
        log = self.run_dock(paths)
        self.assertEqual(log.count("persistent-apps -array-add"), 2)
        for path in paths:
            self.assertIn(path, log)
        self.assertEqual(self.run_dock(paths, enabled=False), "")
