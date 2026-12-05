"""Exercise the optional toolkit without networking or touching user config."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ToolkitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        for name in ("claude", "codex", "uv"):
            path = self.bin / name
            path.write_text(
                '#!/bin/sh\nprintf "%s %s\\n" "${0##*/}" "$*" >> "$HOME/calls"\n'
                'if [ "$2" = get ]; then exit "${GET_STATUS:-1}"; fi\n'
            )
            path.chmod(0o700)

    def run_tool(self, *args, get_status="1"):
        return subprocess.run(
            ["bash", str(ROOT / "scripts/ai_toolkit.sh"), *args],
            env={**os.environ, "HOME": str(self.home),
                 "PATH": str(self.bin) + ":/usr/bin:/bin", "GET_STATUS": get_status,
                 "XDG_STATE_HOME": str(self.home / "state")},
            capture_output=True, text=True,
        )

    def calls(self):
        return (self.home / "calls").read_text().splitlines()

    def test_docs_registration(self):
        self.assertEqual(self.run_tool("docs", "claude", "openai").returncode, 0)
        self.assertEqual(self.run_tool("docs", "codex", "openai").returncode, 0)
        self.assertEqual(self.calls(), [
            "claude mcp get openaiDeveloperDocs",
            "claude mcp add --scope user --transport http openaiDeveloperDocs https://developers.openai.com/mcp",
            "codex mcp get openaiDeveloperDocs",
            "codex mcp add openaiDeveloperDocs --url https://developers.openai.com/mcp",
        ])

    def test_preserve_existing(self):
        self.assertEqual(self.run_tool("docs", "codex", "openai", get_status="0").returncode, 0)
        self.assertEqual(self.calls(), ["codex mcp get openaiDeveloperDocs"])

    def test_exact_versions_and_official_packages(self):
        self.assertEqual(self.run_tool("install", "serena", "1.5.3").returncode, 0)
        self.assertEqual(self.run_tool("install", "graphify", "1.2.3").returncode, 0)
        self.assertEqual(self.calls(), [
            "uv tool install serena-agent==1.5.3", "uv tool install graphifyy==1.2.3",
        ])

    def test_invalid_arguments_do_not_call_tools(self):
        for args in [("install", "graphify", "latest"), ("install", "unknown", "1.2.3"),
                     ("docs", "claude", "unknown"), ("docs", "claude", "context7"), ("docs",), ("status", "extra")]:
            self.assertEqual(self.run_tool(*args).returncode, 2)
        self.assertFalse((self.home / "calls").exists())

    @unittest.skipIf(os.getuid() == 0, "provisioning must run as the unprivileged user")
    def test_provision_installs_pins_and_seeds_docs_only_once(self):
        self.assertEqual(self.run_tool("provision").returncode, 0)
        expected = [
            "uv tool install --python /usr/bin/python3 serena-agent==2.1.0",
            "uv tool install --python /usr/bin/python3 graphifyy==0.9.126",
            "claude mcp get openaiDeveloperDocs",
            "claude mcp add --scope user --transport http openaiDeveloperDocs https://developers.openai.com/mcp",
            "codex mcp get openaiDeveloperDocs",
            "codex mcp add openaiDeveloperDocs --url https://developers.openai.com/mcp",
        ]
        self.assertEqual(self.calls(), expected)
        # A subsequent explicit removal is not undone by devup.
        self.assertEqual(self.run_tool("provision").returncode, 0)
        self.assertEqual(self.calls(), expected + expected[:2])

    @unittest.skipIf(os.getuid() == 0, "provisioning must run as the unprivileged user")
    def test_provision_preserves_existing_entries_and_reports_failure(self):
        self.assertEqual(self.run_tool("provision", get_status="0").returncode, 0)
        self.assertFalse(any("mcp add" in call for call in self.calls()))
        (self.bin / "uv").write_text("#!/bin/sh\nexit 1\n")
        self.assertNotEqual(self.run_tool("provision").returncode, 0)

    def test_guest_wiring(self):
        devctl = (ROOT / "scripts/devctl").read_text()
        provision = (ROOT / "vm/provision.sh").read_text()
        self.assertIn('"ai_toolkit.sh": REPO / "scripts/ai_toolkit.sh"', devctl)
        self.assertIn('/home/agent/.local/bin', devctl)
        self.assertIn('as_agent /bin/bash -c', provision)
        self.assertIn('exec /usr/local/bin/ai-toolkit provision', provision)
        self.assertIn('scripts/devctl exec -- /usr/local/bin/ai-toolkit', (ROOT / "Makefile").read_text())

    def test_status_reports_failed_listing(self):
        path = self.bin / "claude"
        path.write_text("#!/bin/sh\nexit 1\n")
        self.assertEqual(self.run_tool("status").returncode, 1)

    def test_status(self):
        self.assertEqual(self.run_tool("status").returncode, 0)
        self.assertEqual(self.calls(), ["claude mcp list", "codex mcp list", "uv tool list"])
