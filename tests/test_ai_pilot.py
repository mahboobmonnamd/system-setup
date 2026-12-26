"""Native pilot tests use disposable Git repositories, no clients or paid model calls."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ai_pilot.py"
spec = importlib.util.spec_from_file_location("ai_pilot", SCRIPT)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)

benchmark_spec = importlib.util.spec_from_file_location("ai_benchmark", ROOT / "scripts/ai_benchmark.py")
benchmark = importlib.util.module_from_spec(benchmark_spec)
benchmark_spec.loader.exec_module(benchmark)


class PilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env["HOME"] = str(self.home)
        self.repo = self.home / "fixture"
        self.assertEqual(self.run_pilot("fixture", "--directory", self.repo).returncode, 0)
        self.alpha = self.repo / "worktrees/alpha"
        self.beta = self.repo / "worktrees/beta"

    def run_pilot(self, *args, cwd=None, input=None, env=None):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)],
                              env=env or self.env, cwd=cwd, input=input,
                              capture_output=True, text=True)

    def test_all_six_client_configurations_are_local_and_bound(self):
        result = self.run_pilot("configure", "--root", self.alpha, "--pilot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(json.loads(result.stdout)["clients"]), 6)
        for rel in (".mcp.json", ".cursor/mcp.json", ".bob/mcp.json"):
            config = json.loads((self.alpha / rel).read_text())
            self.assertEqual(config["mcpServers"]["toolkit_serena"]["args"][-1], str(self.alpha))
        config = tomllib.loads((self.alpha / ".codex/config.toml").read_text())
        self.assertEqual(config["mcp_servers"]["toolkit_serena"]["args"][-1], str(self.alpha))
        self.assertFalse((self.beta / ".mcp.json").exists())
        self.assertFalse((self.home / ".bob").exists())
        self.assertEqual(subprocess.check_output(["git", "-C", str(self.alpha), "status", "--porcelain"],
                         env=self.env, text=True).strip(), "M example.py")
        self.assertEqual(self.run_pilot("configure", "--root", self.alpha, "--pilot").returncode, 0)
        self.assertEqual(self.run_pilot("rollback", "--root", self.alpha, "--profile", "serena",
                         "--pilot").returncode, 0)
        self.assertFalse((self.alpha / ".mcp.json").exists())

    def test_conflict_preserves_existing_and_does_not_write_others(self):
        path = self.alpha / ".cursor/mcp.json"
        path.parent.mkdir()
        path.write_text("mine")
        result = self.run_pilot("configure", "--root", self.alpha, "--pilot")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(path.read_text(), "mine")
        self.assertFalse((self.alpha / ".mcp.json").exists())

    def test_primary_checkout_and_missing_explicit_pilot_refused(self):
        self.assertNotEqual(self.run_pilot("configure", "--root", self.repo, "--pilot").returncode, 0)
        self.assertNotEqual(self.run_pilot("configure", "--root", self.alpha).returncode, 0)
        self.assertFalse((self.repo / ".mcp.json").exists())

    def test_cross_checkout_server_refused_before_launch(self):
        result = self.run_pilot("serve", "serena", "--root", self.alpha, cwd=self.beta)
        self.assertEqual(result.returncode, 1)
        self.assertIn("CWD does not match", result.stderr)

    def test_stdio_proxy_filters_tool_list_and_denies_writes(self):
        binary = self.home / "serena"
        binary.write_text("#!" + sys.executable + "\n" + """import json, sys
if '--version' in sys.argv:
    print('Serena 2.1.0')
    sys.exit(0)
for line in sys.stdin:
    request = json.loads(line)
    if request['method'] == 'tools/list':
        result = {'tools': [{'name': 'find_symbol'}, {'name': 'replace_symbol_body'}]}
    else:
        result = {'bound': sys.argv[sys.argv.index('--project')+1]}
    print(json.dumps({'jsonrpc':'2.0','id':request['id'],'result':result}), flush=True)
""")
        binary.chmod(0o700)
        env = {**self.env, "PATH": str(self.home) + os.pathsep + self.env["PATH"]}
        requests = [
            {"id": 1, "method": "tools/list"},
            {"id": 2, "method": "tools/call", "params": {"name": "replace_symbol_body", "arguments": {}}},
            {"id": 3, "method": "tools/call", "params": {"name": "find_symbol",
                "arguments": {"relative_path": "../beta/example.py"}}},
            {"id": 4, "method": "tools/call", "params": {"name": "find_symbol", "arguments": {}}},
        ]
        result = self.run_pilot("serve", "serena", "--root", self.alpha, cwd=self.alpha,
                                input="".join(json.dumps(r) + "\n" for r in requests), env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        responses = {r["id"]: r for r in map(json.loads, result.stdout.splitlines())}
        self.assertEqual(responses[1]["result"]["tools"], [{"name": "find_symbol"}])
        self.assertIn("error", responses[2])
        self.assertIn("error", responses[3])
        self.assertEqual(responses[4]["result"]["bound"], str(self.alpha))

    def test_distinct_snapshots_and_stale_index(self):
        self.assertNotEqual(pilot.key(self.alpha), pilot.key(self.beta))
        self.assertNotEqual(pilot.fingerprint(self.alpha), pilot.fingerprint(self.beta))
        with patch.object(pilot, "state_dir", return_value=self.home / "state"):
            manifest = pilot.state(self.alpha) / "graph.json"
            manifest.write_text(json.dumps({"root": str(self.alpha), "project": pilot.project_name(self.alpha),
                "fingerprint": pilot.fingerprint(self.alpha), "version": pilot.CBM_VERSION}))
            self.assertEqual(pilot.require_fresh(self.alpha), pilot.project_name(self.alpha))
            with self.assertRaises(ValueError):
                pilot.scoped_cbm_args(self.alpha, "trace_path", {"project": pilot.project_name(self.beta)})
            with self.assertRaises(ValueError):
                pilot.scoped_cbm_args(self.alpha, "trace_path", {"mode": "cross_service"})
            (self.alpha / "example.py").write_text("new source")
            with self.assertRaisesRegex(ValueError, "stale"):
                pilot.require_fresh(self.alpha)

    def test_unregistered_linked_worktree_is_not_a_pilot(self):
        registry = self.home / ".local/share/ai-toolkit/pilot/fixtures"
        for path in registry.iterdir():
            path.unlink()
        result = self.run_pilot("configure", "--root", self.alpha, "--pilot")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("toolkit-created disposable fixture", result.stderr)

    def test_clone_fixture_at_exact_revision(self):
        revision = subprocess.check_output(["git", "-C", str(self.repo), "rev-parse", "HEAD"],
                                           env=self.env, text=True).strip()
        dest = self.home / "clone"
        result = self.run_pilot("fixture", "--directory", dest, "--source", self.repo, "--revision", revision)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.run_pilot("configure", "--root", dest / "worktrees/alpha", "--pilot").returncode, 0)
        self.assertEqual(subprocess.check_output(["git", "-C", str(dest), "remote"],
                                                env=self.env, text=True), "")

    def test_tagged_cbm_cli_response_and_stale_graph(self):
        binary = self.home / "codebase-memory-mcp"
        binary.write_text("#!" + sys.executable + "\n" + """import json, sys, pathlib, os
if sys.argv[1] == '--version':
    print('codebase-memory-mcp v0.13.0')
elif sys.argv[1] == 'daemon':
    if os.getenv('FAKE_DAEMON') == 'older':
        print('daemon: active (permanent)\\n  build: 0.12.0 (abcd...)')
    else:
        print('daemon: not running')
        sys.exit(1)
elif sys.argv[1] == 'config':
    pass
else:
    assert sys.argv[1] == 'cli'
    tool, args = sys.argv[2], json.loads(sys.argv[3])
    if tool == 'index_repository':
        assert args['repo_path'] == str(pathlib.Path.cwd())
        result = {'project': args['name'], 'status': os.getenv('FAKE_STATUS', 'indexed')}
    elif tool == 'index_status':
        assert args['format'] == 'json'
        result = {'project': args['project'], 'status': 'ready', 'root_path': str(pathlib.Path.cwd())}
    elif tool == 'search_graph':
        assert args['format'] == 'json'
        result = {'project': args['project'], 'source': pathlib.Path('example.py').read_text()}
    else:
        result = {'project': args['project'], 'status': 'deleted'}
    print(json.dumps(result))
""")
        binary.chmod(0o700)
        env = {**self.env, "PATH": str(self.home) + os.pathsep + self.env["PATH"]}
        def cbm(op, *args, root=self.alpha, environment=env):
            return self.run_pilot("cbm", op, "--root", root, "--pilot", *args, cwd=root, env=environment)
        self.assertNotEqual(cbm("index", environment={**env, "FAKE_DAEMON": "older"}).returncode, 0)
        self.assertNotEqual(cbm("index", environment={**env, "FAKE_STATUS": "degraded"}).returncode, 0)
        self.assertEqual(cbm("index").returncode, 0)
        self.assertEqual(cbm("index", root=self.beta).returncode, 0)
        a = cbm("query", "--tool", "search_graph")
        b = cbm("query", "--tool", "search_graph", root=self.beta)
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(b.returncode, 0, b.stderr)
        self.assertIn("alpha", json.loads(a.stdout)["source"])
        self.assertIn("beta", json.loads(b.stdout)["source"])
        self.assertNotEqual(json.loads(a.stdout)["project"], json.loads(b.stdout)["project"])
        (self.alpha / "example.py").write_text("changed")
        self.assertNotEqual(cbm("query", "--tool", "search_graph").returncode, 0)
        self.assertEqual(cbm("delete").returncode, 0)

    def test_path_traversal_and_symlink_escape_refused(self):
        (self.alpha / "outside").symlink_to(self.beta)
        for path in ("../beta/example.py", str(self.beta), "outside/example.py"):
            with self.assertRaises(ValueError):
                pilot.checked_args(self.alpha, {"relative_path": path})


class BenchmarkTests(unittest.TestCase):
    def test_vendor_token_fields_not_conflated(self):
        self.assertEqual(benchmark.usage("bob-shell", json.dumps({"type": "result", "status": "success",
            "stats": {"input_tokens": 12, "cache_read_tokens": 8, "output_tokens": 4, "task_id": "private"}})),
            {"input_tokens": 12, "cache_read_tokens": 8, "output_tokens": 4})
        event = json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10, "cached_input_tokens": 4}})
        self.assertEqual(benchmark.usage("codex", event + "\n" + event),
                         {"input_tokens": 20, "cached_input_tokens": 8})
        self.assertIsNone(benchmark.usage("cursor", '{"type":"result"}'))
        self.assertIsNone(benchmark.usage("bob-shell", '{"type":"result","status":"error","stats":{"input_tokens":10}}'))
        self.assertEqual(benchmark.usage("bob-ide", '{"context_tokens":1000,"mcp_context_tokens":200}'),
                         {"context_tokens": 1000, "mcp_context_tokens": 200})


    def test_paired_summary_requires_same_snapshot_quality_and_tool_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "metrics.jsonl"
            base = {"client": "codex", "client_version": "fixture", "model": "fixture",
                    "revision": "commit", "fixture": "fixture", "snapshot": "same",
                    "task": "trace", "pair_id": "1", "profile": "native", "quality": "pass",
                    "tool_evidence": "native", "usage": {"input_tokens": 90, "output_tokens": 10}}
            candidate = {**base, "profile": "serena", "tool_evidence": "serena",
                         "usage": {"input_tokens": 60, "output_tokens": 10}}
            wrong = {**candidate, "profile": "both", "tool_evidence": "unverified"}
            other = {**candidate, "profile": "cbm", "snapshot": "different"}
            path.write_text("".join(json.dumps(row) + "\n" for row in (base, candidate, wrong, other)))
            comparisons = {item["profile"]: item for item in benchmark.summarize(path)["comparisons"]}
            self.assertAlmostEqual(comparisons["serena"]["median_savings_percent"], 30)
            self.assertIsNone(comparisons["both"]["median_savings_percent"])
            self.assertNotIn("cbm", comparisons)


if __name__ == "__main__":
    unittest.main()
