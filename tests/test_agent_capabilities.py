"""Fixture checks for the guest-only, read-only agent capability report."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "vm/agent-capabilities.sh"


class CapabilityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.log = self.home / "calls"
        self.env = {
            **os.environ,
            "PATH": str(self.home) + os.pathsep + os.environ["PATH"],
            "HERDR_PANE_ID": "fixture-pane",
            "TRACE": str(self.log),
        }
        for name, body in (
            ("uname", "echo Linux"),
            ("id", "echo 1000"),
            ("timeout", 'shift; exec "$@"'),
            ("git", 'printf "git %s\\n" "$*" >> "$TRACE"; echo secret-output'),
            ("gh", 'printf "gh %s\\n" "$*" >> "$TRACE"; echo secret-output'),
            ("herdr", 'printf "herdr %s\\n" "$*" >> "$TRACE"; echo secret-output; '
                      'if [ "${FAIL_HERDR:-}" = yes ] && [ "$1" = pane ]; then exit 1; fi'),
            ("ws", 'printf "ws %s\\n" "$*" >> "$TRACE"'),
            ("claude", 'printf "claude %s\\n" "$*" >> "$TRACE"'),
            ("codex", 'printf "codex %s\\n" "$*" >> "$TRACE"'),
        ):
            path = self.home / name
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o755)

    def run_probe(self, *args):
        return subprocess.run(["bash", SCRIPT, *args], env=self.env, text=True,
                              capture_output=True)

    def test_local_does_not_contact_network_or_herdr_socket(self):
        result = self.run_probe("--local")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), [
            "git --version", "gh --version", "herdr --version", "ws --help",
            "claude --version", "codex --version",
        ])

    def test_full_probe_uses_only_read_operations_and_hides_outputs(self):
        result = self.run_probe("owner/repo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("secret-output", result.stdout + result.stderr)
        self.assertIn("PASS Herdr pane listing", result.stdout)
        self.assertEqual(self.log.read_text().splitlines()[-4:], [
            "git ls-remote --exit-code https://github.com/owner/repo.git HEAD",
            "gh repo view owner/repo --json nameWithOwner",
            "herdr status server", "herdr pane list",
        ])

    def test_denied_or_missing_herdr_context_reports_failure(self):
        self.env["FAIL_HERDR"] = "yes"
        result = self.run_probe("owner/repo")
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL Herdr pane listing", result.stdout)
        self.env.pop("HERDR_PANE_ID")
        result = self.run_probe("owner/repo")
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL Herdr context", result.stdout)

    def test_invalid_repo_does_not_issue_network_or_socket_operations(self):
        result = self.run_probe("https://token@example.invalid/repo")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("ls-remote", self.log.read_text())
        self.assertNotIn("pane list", self.log.read_text())

    def test_tools_are_provisioned_only_inside_guest(self):
        self.assertIn('"agent-capabilities.sh": REPO / "vm/agent-capabilities.sh"',
                      (ROOT / "scripts/devctl").read_text())
        self.assertIn('"$assets/agent-capabilities.sh" /usr/local/bin/agent-capabilities',
                      (ROOT / "vm/provision.sh").read_text())
        self.assertNotIn("agent-capabilities", (ROOT / "scripts/host_config.sh").read_text())


if __name__ == "__main__":
    unittest.main()
