"""The hourly vault sync must keep the vault path chosen at install time."""

from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SyncInstall(unittest.TestCase):
    def install(self, home, extra):
        binary = home / "bin"
        binary.mkdir()
        (binary / "launchctl").write_text("#!/bin/sh\nexit 0\n")
        (binary / "launchctl").chmod(0o755)
        subprocess.run(["bash", str(ROOT / "scripts/obsidian_sync_install.sh")], check=True,
                       capture_output=True, env={"HOME": str(home), "PATH": f"{binary}:/usr/bin:/bin", **extra})
        plist = home / "Library/LaunchAgents/local.system-setup.obsidian-vault-sync.plist"
        return plistlib.loads(plist.read_bytes())["EnvironmentVariables"]["OBSIDIAN_VAULT"]

    def test_chosen_vault_reaches_launchd(self):
        with tempfile.TemporaryDirectory() as directory:
            vault = f"{directory}/My <Notes> & more"
            self.assertEqual(self.install(Path(directory), {"OBSIDIAN_VAULT": vault}), vault)

    def test_default_vault_is_generic(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(self.install(Path(directory), {}), f"{directory}/Documents/Notes")


if __name__ == "__main__":
    unittest.main()
