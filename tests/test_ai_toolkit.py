"""Exercise the optional toolkit without networking or touching user config."""
import json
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
        for name in ("claude", "codex", "uv", "mise"):
            path = self.bin / name
            path.write_text(
                '#!/bin/sh\nprintf "%s %s\\n" "${0##*/}" "$*" >> "$HOME/calls"\n'
                'if [ "$2" = get ]; then exit "${GET_STATUS:-1}"; fi\n'
            )
            path.chmod(0o700)

    def run_tool(self, *args, get_status="1", cwd=None):
        env = {**os.environ, "HOME": str(self.home),
               "PATH": str(self.bin) + ":/usr/bin:/bin", "GET_STATUS": get_status}
        env["XDG_DATA_HOME"] = str(self.home / "ignored")  # Codex does not pass it on
        for key in [k for k in env if k.startswith("GIT_")]:
            env.pop(key)
        return subprocess.run(
            ["bash", str(ROOT / "scripts/ai_toolkit.sh"), *args],
            env=env, cwd=cwd, capture_output=True, text=True,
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
        self.assertEqual(self.run_tool("install", "memory", "2.2.3").returncode, 0)
        self.assertEqual(self.calls(), [
            "uv tool install serena-agent==1.5.3",
            "mise install node@24",
            "mise exec node@24 -- npm install --prefix server --save-exact --no-fund --no-audit "
            "@modelcontextprotocol/server-memory@2.2.3",
        ])

    def test_memory_registration_preserves_existing(self):
        script = str((ROOT / "scripts/ai_toolkit.sh").resolve())
        self.assertEqual(self.run_tool("memory", "claude").returncode, 0)
        self.assertEqual(self.run_tool("memory", "codex").returncode, 0)
        self.assertEqual(self.run_tool("memory", "codex", get_status="0").returncode, 0)
        self.assertEqual(self.calls(), [
            "claude mcp get memory",
            f"claude mcp add --scope user memory -- bash {script} memory-server",
            "codex mcp get memory",
            f"codex mcp add memory -- bash {script} memory-server",
            "codex mcp get memory",
        ])

    def serena_args(self):
        context = self.home / ".serena/contexts/ai-toolkit-readonly.yml"
        mode = self.home / ".serena/modes/ai-toolkit-readonly.yml"
        return (f"--context {context} --add-mode {mode} --language-backend LSP "
                "--agent-interface tools --enable-web-dashboard false")

    def fake_serena(self):
        path = self.bin / "serena"
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o700)
        return path

    def test_serena_registration_is_read_only_and_preserves_existing(self):
        self.assertEqual(self.run_tool("serena", "claude").returncode, 1)  # not installed
        self.assertFalse((self.home / "calls").exists())
        serena = self.fake_serena()
        self.assertEqual(self.run_tool("serena", "claude").returncode, 0)
        self.assertEqual(self.run_tool("serena", "codex").returncode, 0)
        self.assertEqual(self.run_tool("serena", "codex", get_status="0").returncode, 0)
        start = f"{serena} start-mcp-server --project-from-cwd {self.serena_args()}"
        self.assertEqual(self.calls(), [
            "claude mcp get serena",
            f"claude mcp add --scope user serena -- {start}",
            "codex mcp get serena",
            f"codex mcp add serena -- {start}",
            "codex mcp get serena",
        ])
        context = (self.home / ".serena/contexts/ai-toolkit-readonly.yml").read_text()
        for tool in ("replace_symbol_body", "rename_symbol", "execute_shell_command", "write_memory"):
            self.assertIn(f"  - {tool}\n", context)
        mode = (self.home / ".serena/modes/ai-toolkit-readonly.yml").read_text()
        for tool in ("replace_symbol_body", "write_memory", "serena_repl", "jet_brains_rename"):
            self.assertIn(f"  - {tool}\n", mode)

    def test_serena_cursor_writes_an_untracked_project_file(self):
        serena = self.fake_serena()
        outside = self.home / "outside"
        outside.mkdir()
        self.assertEqual(self.run_tool("serena", "cursor", cwd=outside).returncode, 1)
        repo = self.home / "app"
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=clean)
        self.assertEqual(self.run_tool("serena", "cursor", cwd=repo).returncode, 0)
        config = repo / ".cursor/mcp.json"
        server = json.loads(config.read_text())["mcpServers"]["serena"]
        self.assertEqual(server["command"], str(serena))
        self.assertEqual(server["args"][:3], ["start-mcp-server", "--project", "${workspaceFolder}"])
        self.assertEqual(" ".join(server["args"][3:]), self.serena_args())
        status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                                check=True, env=clean, capture_output=True, text=True)
        self.assertEqual(status.stdout, "")
        linked = self.home / "linked"
        subprocess.run(["git", "init", "-q", str(linked)], check=True, env=clean)
        (linked / ".cursor").symlink_to(outside)
        self.assertEqual(self.run_tool("serena", "cursor", cwd=linked).returncode, 1)
        self.assertEqual(list(outside.iterdir()), [])
        config.write_text("mine")
        self.assertEqual(self.run_tool("serena", "cursor", cwd=repo).returncode, 1)
        self.assertEqual(config.read_text(), "mine")

    def test_memory_server_uses_one_private_file_per_repository(self):
        entry = (self.home / ".local/share/ai-toolkit/memory/server/node_modules"
                 / "@modelcontextprotocol/server-memory/dist/index.js")
        (self.bin / "mise").write_text('#!/bin/sh\nprintf "%s %s\\n" "$MEMORY_FILE_PATH" "$*" >> "$HOME/calls"\n')
        outside = self.home / "outside"
        outside.mkdir()
        self.assertEqual(self.run_tool("memory-server", cwd=outside).returncode, 1)  # not installed
        entry.parent.mkdir(parents=True)
        entry.touch()
        self.assertEqual(self.run_tool("memory-server", cwd=outside).returncode, 1)  # not a checkout
        files = []
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for name in ("app", "other"):
            repo = self.home / name
            subprocess.run([*git, "init", "-q", str(repo)], check=True, env=clean)
            subprocess.run([*git, "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "x"],
                           check=True, env=clean)
            subprocess.run([*git, "-C", str(repo), "worktree", "add", "-q", str(self.home / f"{name}-wt")],
                           check=True, env=clean)
            (repo / "src").mkdir()
            self.assertEqual(self.run_tool("memory-server", cwd=repo / "src").returncode, 0)
            self.assertEqual(self.run_tool("memory-server", cwd=self.home / f"{name}-wt").returncode, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 4)
        for call in calls:
            path, args = call.split(" ", 1)
            self.assertEqual(args, f"exec node@24 -- node {entry}")
            files.append(Path(path))
        self.assertEqual(files[0], files[1])
        self.assertNotEqual(files[1], files[2])
        self.assertTrue(files[0].name.startswith("app-") and files[0].suffix == ".jsonl")
        self.assertEqual(files[0].parent, entry.parents[5] / "projects")
        self.assertEqual(files[0].parent.stat().st_mode & 0o777, 0o700)

    def test_invalid_arguments_do_not_call_tools(self):
        for args in [("install", "memory", "latest"), ("install", "graphify", "1.2.3"),
                     ("memory", "other"), ("memory",), ("memory-server", "extra"), ("install", "unknown", "1.2.3"),
                     ("docs", "claude", "unknown"), ("docs", "claude", "context7"), ("docs",), ("status", "extra"), ("serena",), ("serena", "other")]:
            self.assertEqual(self.run_tool(*args).returncode, 2)
        self.assertFalse((self.home / "calls").exists())

    def test_guest_wiring_preserves_lifecycle_and_optional_activation(self):
        provision = (ROOT / "vm/provision.sh").read_text()
        devctl = (ROOT / "scripts/devctl").read_text()
        make = (ROOT / "Makefile").read_text()
        self.assertIn('"ai_toolkit.sh": REPO / "scripts/ai_toolkit.sh"', devctl)
        self.assertIn('install_cli_archive uv', provision)
        self.assertIn('package=serena-agent==2.1.0', provision)
        self.assertNotIn('graphify', provision + (ROOT / "vm/accept.sh").read_text())
        self.assertIn('as_agent /bin/bash -c', provision)
        self.assertNotIn('configure-statusline', provision)
        self.assertIn('flock --shared --nonblock', provision)
        self.assertNotIn('openaiDeveloperDocs', provision)
        self.assertIn('scripts/devctl exec -- /usr/local/bin/ai-toolkit', make)

    def test_native_default_and_explicit_guest_dispatch(self):
        sandbox = self.home / "dispatch"
        (sandbox / "scripts").mkdir(parents=True)
        (sandbox / "Makefile").write_text((ROOT / "Makefile").read_text())
        (sandbox / "scripts/ai_toolkit.sh").write_text("echo native:$*")
        guest = sandbox / "scripts/devctl"
        guest.write_text("#!/bin/sh\necho guest:$*\n")
        guest.chmod(0o700)
        uname = self.bin / "uname"
        uname.write_text("#!/bin/sh\necho Darwin\n")
        uname.chmod(0o700)
        env = {**os.environ, "PATH": str(self.bin) + ":/usr/bin:/bin"}
        for key in ("AI_TOOLKIT_NATIVE", "AI_TOOLKIT_LIMA", "ARGS", "MAKEFLAGS"):
            env.pop(key, None)

        def invoke(*args):
            return subprocess.run(["make", "ai-toolkit", *args], cwd=sandbox,
                                  env=env, capture_output=True, text=True)

        self.assertEqual(invoke().stdout.strip(), "native:status")
        self.assertEqual(invoke("AI_TOOLKIT_NATIVE=1").stdout.strip(), "native:status")
        self.assertEqual(invoke("AI_TOOLKIT_LIMA=1").stdout.strip(),
                         "guest:exec -- /usr/local/bin/ai-toolkit status")
        self.assertNotEqual(invoke("AI_TOOLKIT_LIMA=1", "AI_TOOLKIT_NATIVE=1").returncode, 0)
        self.assertNotEqual(invoke("AI_TOOLKIT_LIMA=true").returncode, 0)
        self.assertNotEqual(invoke("AI_TOOLKIT_NATIVE=2").returncode, 0)
        uname.write_text("#!/bin/sh\necho Linux\n")
        self.assertNotEqual(invoke("AI_TOOLKIT_LIMA=1").returncode, 0)
        self.assertEqual(invoke().stdout.strip(), "native:status")

    def test_optional_install_failure_is_only_a_warning(self):
        # Execute only the scoped install step with a fake unprivileged launcher.
        provision = (ROOT / "vm/provision.sh").read_text()
        start = provision.index("package=serena-agent==")
        end = provision.index("retry when idle\" >&2", start) + len("retry when idle\" >&2")
        loop = provision[start:end]
        result = subprocess.run(["bash", "-ec", "as_agent() { printf '%s\\n' \"${@: -1}\"; return 1; }\n" + loop],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), ["serena-agent==2.1.0"])
        self.assertEqual(result.stderr.count("warning: optional toolkit install failed"), 1)

    def test_status_reports_failed_listing(self):
        path = self.bin / "claude"
        path.write_text("#!/bin/sh\nexit 1\n")
        self.assertEqual(self.run_tool("status").returncode, 1)

    def test_status(self):
        self.assertEqual(self.run_tool("status").returncode, 0)
        self.assertEqual(self.calls(), ["claude mcp list", "codex mcp list", "uv tool list"])
