import json
import os
import plistlib
import struct
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "desktop/macos/install.sh"


class DesktopAssetTests(unittest.TestCase):
    def test_icon_source_and_bundle_metadata(self):
        directory = INSTALL.parent
        data = (directory / "DevMonitor.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", data[16:24]), (1024, 1024))
        self.assertEqual(plistlib.loads((directory / "Info.plist").read_bytes())["CFBundleIconFile"],
                         "DevMonitor.icns")

    def test_monitor_opt_in_and_independent_update(self):
        def dry(*args):
            return subprocess.run(["make", "-n", *args], cwd=ROOT, check=True,
                                  capture_output=True, text=True).stdout
        self.assertNotIn("install.sh", dry("vm", "MONITOR=0"))
        self.assertIn("desktop/macos/install.sh", dry("vm", "MONITOR=1"))
        output = dry("monitor")
        self.assertIn("desktop/macos/install.sh", output)
        self.assertNotIn("brew bundle", output)
        self.assertNotIn("devctl", output)


@unittest.skipUnless(sys.platform == "darwin" and
                     subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode == 0,
                     "the desktop monitor builds on macOS with the Command Line Tools")
class DesktopBuildTests(unittest.TestCase):
    def test_app_builds_reads_a_real_snapshot_and_uninstalls(self):
        with tempfile.TemporaryDirectory() as temp:
            # A private Claude directory keeps the account's own settings untouched.
            env = {**os.environ, "DEST": temp, "CLAUDE_CONFIG_DIR": temp + "/claude", "HOME": temp}

            def run(*command, **options):
                result = subprocess.run(command, capture_output=True, env=env, timeout=600, **options)
                self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
                return result.stdout

            run(INSTALL, "--mac-only")
            contents = Path(temp) / "DevMonitor.app/Contents"
            self.assertFalse((contents / "Resources/devctl-path.txt").exists())
            self.assertEqual((contents / "Resources/DevMonitor.icns").read_bytes()[:4], b"icns")
            snapshot = run("/usr/bin/python3", "-I", contents / "Resources/devmon.py",
                           "snapshot", "--state", Path(temp) / "state.json")
            self.assertEqual(json.loads(snapshot)["guest"]["status"], "not_configured")
            checked = run(contents / "MacOS/DevMonitor", "--check", input=snapshot)
            self.assertIn(b"guest not_configured", checked)
            line = json.loads((Path(temp) / "claude/settings.json").read_text())["statusLine"]["command"]
            self.assertIn(b"limits not reported", run("/bin/sh", "-c", line, input=b"{}"))
            run(INSTALL, "--uninstall")
            self.assertNotIn("statusLine", json.loads((Path(temp) / "claude/settings.json").read_text()))
            self.assertFalse((Path(temp) / "DevMonitor.app").exists())


if __name__ == "__main__":
    unittest.main()
