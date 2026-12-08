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
                 "PATH": str(self.bin) + ":/usr/bin:/bin", "GET_STATUS": get_status},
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

    def test_guest_wiring_preserves_lifecycle_and_optional_activation(self):
        provision = (ROOT / "vm/provision.sh").read_text()
        devctl = (ROOT / "scripts/devctl").read_text()
        make = (ROOT / "Makefile").read_text()
        self.assertIn('"ai_toolkit.sh": REPO / "scripts/ai_toolkit.sh"', devctl)
        self.assertIn('install_cli_archive uv', provision)
        self.assertIn('serena-agent==2.1.0 graphifyy==0.9.126', provision)
        self.assertIn('as_agent /bin/bash -c', provision)
        self.assertIn('configure-statusline', provision)
        self.assertIn('flock --shared --nonblock', provision)
        self.assertNotIn('openaiDeveloperDocs', provision)
        self.assertIn('scripts/devctl exec -- /usr/local/bin/ai-toolkit', make)

    def test_optional_install_failure_does_not_skip_second_package(self):
        # Execute only the scoped install loop with a fake unprivileged launcher.
        provision = (ROOT / "vm/provision.sh").read_text()
        start = provision.index("for package in serena-agent==")
        end = provision.index("\ndone", start) + len("\ndone")
        loop = provision[start:end]
        result = subprocess.run(["bash", "-ec", "as_agent() { printf '%s\\n' \"${@: -1}\"; return 1; }\n" + loop],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), ["serena-agent==2.1.0", "graphifyy==0.9.126"])
        self.assertEqual(result.stderr.count("warning: optional toolkit install failed"), 2)

    def test_status_reports_failed_listing(self):
        path = self.bin / "claude"
        path.write_text("#!/bin/sh\nexit 1\n")
        self.assertEqual(self.run_tool("status").returncode, 1)

    def test_status(self):
        self.assertEqual(self.run_tool("status").returncode, 0)
        self.assertEqual(self.calls(), ["claude mcp list", "codex mcp list", "uv tool list"])
