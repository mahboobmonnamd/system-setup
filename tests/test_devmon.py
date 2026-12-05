import contextlib
import fcntl
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


devmon = load("devmon")
workspace = load("workspace")
top = load("devmon_top")

NOW = int(time.time())  # observation files are pruned by their real age
SINCE = NOW - 3600


def stamp(at):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at))


def lines(path, *values, partial=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as output:
        output.write("".join(json.dumps(value) + "\n" for value in values) + partial)


def claude_line(message, at, output, request="r1"):
    return {"type": "assistant", "requestId": request, "timestamp": stamp(at), "message": {
        "id": message, "content": "PRIVATE PROMPT", "usage": {
            "input_tokens": 10, "output_tokens": output,
            "cache_read_input_tokens": 100, "cache_creation_input_tokens": 5}}}


def codex_line(at, turns, primary=40.0, limit_id="codex", primary_minutes=300):
    usage = lambda n: {"input_tokens": 1000 * n, "cached_input_tokens": 600 * n,
                       "output_tokens": 50 * n, "total_tokens": 1050 * n}
    return {"timestamp": stamp(at), "type": "event_msg", "payload": {"type": "token_count", "info": {
        "total_token_usage": usage(turns), "last_token_usage": usage(1)}, "rate_limits": {
        "limit_id": limit_id,
        "primary": {"used_percent": primary, "window_minutes": primary_minutes, "resets_at": NOW + 100},
        "secondary": {"used_percent": 81.0, "window_minutes": 10080, "resets_at": NOW + 9000}}}}


class Temporary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.paths = {"claude": self.base / "claude", "codex": self.base / "codex",
                      "state": self.base / "state"}


class UsageTests(Temporary):
    def test_unused_providers_are_omitted(self):
        self.assertEqual(devmon.providers(self.paths, now=NOW, since=SINCE), [])

    def test_claude_tokens_count_each_response_once_across_files_and_reads(self):
        first = self.paths["claude"] / "projects/p/a.jsonl"
        lines(first, claude_line("m1", NOW - 60, 1), claude_line("m1", NOW - 59, 7),
              claude_line("old", SINCE - 60, 999))
        # A resumed session repeats history; an unfinished line is not yet readable.
        lines(self.paths["claude"] / "projects/p/b.jsonl", claude_line("m1", NOW - 60, 7),
              partial=json.dumps(claude_line("m2", NOW - 30, 3)))
        for path in (self.paths["claude"] / "projects/p").iterdir():
            os.utime(path, (NOW, NOW))
        cache = devmon.LineCache()
        report = devmon.claude_tokens(self.paths["claude"], SINCE, cache)
        self.assertEqual((report["input"], report["output"], report["cache_read"], report["cache_write"]),
                         (10, 7, 100, 5))
        with open(self.paths["claude"] / "projects/p/b.jsonl", "a") as output:
            output.write("\n")
        os.utime(self.paths["claude"] / "projects/p/b.jsonl", (NOW, NOW))
        self.assertEqual(devmon.claude_tokens(self.paths["claude"], SINCE, cache)["output"], 10)
        self.assertNotIn("PRIVATE", json.dumps(report) + repr(cache.files))

    def test_codex_limits_match_duration_and_ignore_model_specific_allowances(self):
        path = self.paths["codex"] / "sessions/2027/01/01/rollout-a.jsonl"
        lines(path, codex_line(NOW - 50, 1), codex_line(NOW - 10, 2, primary=99, limit_id="codex_other"))
        os.utime(path, (NOW, NOW))
        found = devmon.codex_limits(self.paths["codex"], NOW)
        self.assertEqual(found["five_hour"], {"used_percent": 40.0, "resets_at": NOW + 100,
                                              "observed_at": NOW - 50})
        self.assertEqual(found["weekly"]["used_percent"], 81.0)
        lines(path, codex_line(NOW - 5, 3, primary_minutes=60))
        os.utime(path, (NOW, NOW))
        # An unknown window length is not presented as the five-hour limit.
        self.assertEqual(devmon.codex_limits(self.paths["codex"], NOW)["five_hour"]["observed_at"], NOW - 50)

    def test_codex_tokens_are_todays_increase_and_repeats_add_nothing(self):
        path = self.paths["codex"] / "sessions/2027/01/01/rollout-a.jsonl"
        lines(path, codex_line(SINCE - 100, 1), codex_line(NOW - 50, 2), codex_line(NOW - 40, 2),
              codex_line(NOW - 30, 3))
        os.utime(path, (NOW, NOW))
        report = devmon.codex_tokens(self.paths["codex"], SINCE, devmon.LineCache())
        self.assertEqual((report["input"], report["cache_read"], report["output"]), (800, 1200, 100))

    def test_forked_codex_session_does_not_recount_inherited_totals(self):
        path = self.paths["codex"] / "sessions/2027/01/01/rollout-fork.jsonl"
        lines(path, codex_line(NOW - 50, 40))
        os.utime(path, (NOW, NOW))
        self.assertEqual(devmon.codex_tokens(self.paths["codex"], SINCE, devmon.LineCache())["output"], 50)

    def payload(self, used, api_ms, session="s1"):
        return {"session_id": session, "cost": {"total_api_duration_ms": api_ms}, "rate_limits": {
            "five_hour": {"used_percentage": used, "resets_at": NOW + 600},
            "seven_day": {"used_percentage": 20, "resets_at": NOW + 6000}}}

    def test_statusline_redraws_do_not_refresh_freshness(self):
        state = self.paths["state"]
        devmon.statusline_record(self.payload(30, 5), state, NOW)
        devmon.statusline_record(self.payload(30, 5), state, NOW + 900)
        self.assertEqual(devmon.claude_limits(state)["five_hour"]["observed_at"], NOW)
        devmon.statusline_record(self.payload(35, 8), state, NOW + 1000)
        self.assertEqual(devmon.claude_limits(state)["five_hour"]["used_percent"], 35)

    def test_an_idle_session_cannot_replace_a_newer_observation(self):
        state = self.paths["state"]
        devmon.statusline_record(self.payload(10, 5, "idle"), state, NOW)
        devmon.statusline_record(self.payload(60, 5, "busy"), state, NOW + 100)
        devmon.statusline_record(self.payload(10, 5, "idle"), state, NOW + 200)
        self.assertEqual(devmon.claude_limits(state)["five_hour"]["used_percent"], 60)

    def test_missing_limits_stay_missing(self):
        devmon.statusline_record({"session_id": "s", "context_window": {"total_input_tokens": 10 ** 9}},
                                 self.paths["state"], NOW)
        self.assertEqual(devmon.claude_limits(self.paths["state"]), {"five_hour": None, "weekly": None})

    def test_window_states_never_assume_a_reset_restored_the_allowance(self):
        value = devmon.window(90, NOW + 10, NOW)
        self.assertEqual(devmon.window_state(value, NOW), "fresh")
        self.assertEqual(devmon.window_state(value, NOW + 11), "expired")
        value = devmon.window(90, NOW + 90000, NOW)
        self.assertEqual(devmon.window_state(value, NOW + devmon.STALE_AFTER + 1), "stale")
        self.assertEqual(devmon.window_state(None, NOW), "unavailable")
        for bad in (True, float("nan"), -1, "5"):
            self.assertIsNone(devmon.window(bad, NOW, NOW))

    def test_statusline_command_survives_bad_input(self):
        result = subprocess.run([sys.executable, "-B", SCRIPTS / "workspace.py", "--root", self.base / "none",
                                 "statusline"], input="not json", text=True, capture_output=True,
                                env={**os.environ, "HOME": str(self.base)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.base / "none").exists())


class FakeSystem(top.System):
    """Fixture proc and cgroup trees; every sample is one second after the last."""

    def __init__(self, base, units):
        super().__init__(base / "proc", base / "cgroup")
        self.ticks, self.page, self.units, self.now = 100, 4096, units, 1000.0

    def monotonic(self):
        self.now += 1
        return self.now

    def systemctl(self, ws):
        return self.units


class MonitorTests(Temporary):
    def setUp(self):
        super().setUp()
        self.root = self.base / "managed"
        self.proc, self.cgroup = self.base / "proc", self.base / "cgroup"
        self.write(self.proc / "stat", "cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 1\ncpu1 1\n")
        self.write(self.proc / "meminfo", "MemTotal: 8000 kB\nMemAvailable: 6000 kB\n")
        self.scope = "/user.slice/app.slice/agent-task:alpha:42.scope"
        self.box = "/user.slice/user.slice/libpod-" + "ab" * 32 + ".scope"
        self.group(self.scope, usage=1_000_000, current=5000, inactive=2000, limit="9000")
        self.group(self.box, usage=0, current=700, inactive=0, limit="max")
        self.process(42, "bash", self.scope)
        self.process(43, "evil\x1b[2J", self.scope + "/child")
        self.process(50, "postgres", self.box + "/container")
        self.process(51, "conmon", "/user.slice/user.slice/libpod-conmon-" + "ab" * 32 + ".scope")
        self.process(60, "claude", "/user.slice/session-3.scope")
        self.task("alpha", leased=True)
        self.task("beta")
        self.units = (f"Id=agent-task:alpha:42.scope\nControlGroup={self.scope}\nActiveState=active\n"
                      "ActiveEnterTimestampMonotonic=401000000\n")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def group(self, path, usage, current, inactive, limit):
        base = self.cgroup / path.lstrip("/")
        for name, text in (("cpu.stat", f"usage_usec {usage}\n"), ("memory.current", f"{current}\n"),
                           ("memory.stat", f"inactive_file {inactive}\n"), ("memory.max", limit + "\n")):
            self.write(base / name, text)

    def process(self, pid, name, group):
        base = self.proc / str(pid)
        self.write(base / "stat", f"{pid} ({name}) S " + " ".join(["0"] * 10 + ["100", "0"] + ["0"] * 6 + ["7"]))
        self.write(base / "statm", "10 3 0")
        self.write(base / "cgroup", f"0::{group}\n")

    def task(self, name, leased=False):
        task = self.root / name
        (task / "checkout/.git").mkdir(parents=True)
        (task / "active").touch()
        (task / "lease").touch()
        (task / "checkout/.git/config").write_text(
            '[remote "origin"]\n\turl = https://user:secret-token@github.com/owner/repo.git\n')
        info = (task / "lease").stat()
        if leased:
            self.write(self.proc / "locks",
                       f"1: FLOCK  ADVISORY  WRITE 42 {os.major(info.st_dev):02x}:{os.minor(info.st_dev):02x}:"
                       f"{info.st_ino} 0 EOF\n")

    def collect(self, units=None):
        system = FakeSystem(self.base, self.units if units is None else units)
        collector = top.Collector(workspace, self.root, system)
        collector.sample()
        self.group(self.scope, usage=1_500_000, current=5000, inactive=2000, limit="9000")
        return collector.sample()

    def test_leases_containers_and_other_processes_are_kept_apart(self):
        snapshot = self.collect()
        alpha, beta = snapshot["tasks"]
        self.assertEqual((alpha["leased"], alpha["scopes"], alpha["processes"]), (True, 1, 2))
        self.assertAlmostEqual(alpha["cpu"], 50.0)
        self.assertEqual((alpha["memory"], alpha["working_set"], alpha["memory_limit"]), (5000, 3000, 9000))
        self.assertAlmostEqual(alpha["duration"], 601.0)
        self.assertEqual((beta["leased"], beta["scopes"], beta["memory"], beta["processes"]),
                         (False, 0, None, None))
        self.assertEqual([(box["id"], box["processes"], box["memory"]) for box in snapshot["containers"]],
                         [("ab" * 6, 1, 700)])
        self.assertEqual(snapshot["outside"]["user"]["processes"], 1)
        self.assertEqual(snapshot["outside"]["containers-helper"]["processes"], 1)

    def test_unavailable_systemd_is_unknown_rather_than_zero(self):
        system = FakeSystem(self.base, None)
        snapshot = top.Collector(workspace, self.root, system).sample()
        self.assertFalse(snapshot["scopes_known"])
        self.assertIsNone(snapshot["tasks"][0]["scopes"])
        self.assertIsNone(snapshot["tasks"][0]["cpu"])
        with patch.object(devmon, "providers", return_value=[]):
            report = top.aggregate(workspace, devmon, self.root, system=system, pause=0)
        self.assertIsNone(report["workspaces"]["active"])

    def test_report_is_printable_and_hides_remote_credentials(self):
        snapshot = self.collect()
        text = "\n".join(top.render(snapshot, None, [], devmon, NOW))
        self.assertIn("repo (clone)", text)
        self.assertIn("OUTSIDE TASK LEASES", text)
        self.assertNotIn("secret-token", text)
        self.assertNotIn("\x1b", text)

    def test_aggregate_carries_no_names(self):
        with patch.object(devmon, "providers", return_value=[]):
            report = top.aggregate(workspace, devmon, self.root, pause=0,
                                   system=FakeSystem(self.base, self.units))
        self.assertEqual(report["workspaces"], {"projects": 0, "tasks": 2, "active": 1, "containers": 1})
        text = json.dumps(report, allow_nan=False)
        for private in ("alpha", "beta", "postgres", "claude", "repo", str(self.base), "ababab"):
            self.assertNotIn(private, text)

    def test_watching_never_takes_a_lease(self):
        with patch.object(fcntl, "flock", side_effect=AssertionError("monitor locked a file")):
            self.collect()

    def test_real_lease_is_seen_in_proc_locks(self):
        if not os.path.exists("/proc/locks"):
            self.skipTest("Linux only")
        with workspace.directory(self.root / "beta") as task, workspace.lease(task, "beta"):
            _, tasks = top.task_inventory(workspace, top.System(), self.root)
        self.assertTrue(tasks[1]["leased"])

    def test_monitor_commands_create_nothing(self):
        if not os.path.exists("/proc/stat"):
            self.skipTest("Linux only")
        missing = self.base / "absent"
        env = {**os.environ, "HOME": str(self.base), "XDG_RUNTIME_DIR": "/nonexistent"}
        for command in (["top", "--once"], ["metrics"]):
            result = subprocess.run([sys.executable, "-B", SCRIPTS / "workspace.py", "--root", missing, *command],
                                    capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(missing.exists())
        self.assertEqual(json.loads(result.stdout)["workspaces"]["tasks"], 0)

    def test_disk_totals_use_du_and_follow_no_links(self):
        (self.root / "alpha/cache").symlink_to(self.base)
        storage = top.Storage(workspace, self.root)
        storage.measure()
        self.assertGreater(storage.sizes[("alpha", "checkout")], 0)
        self.assertEqual(storage.sizes[("alpha", "cache")], 0)


class PackagingTests(unittest.TestCase):
    def test_guest_provisioning_ships_both_monitor_modules(self):
        controller = (SCRIPTS / "devctl").read_text()
        provision = (SCRIPTS.parent / "vm/provision.sh").read_text()
        for name in ("devmon.py", "devmon_top.py"):
            self.assertIn(f'"{name}": REPO / "scripts/{name}"', controller)
            self.assertIn(f'"$assets/{name}"', provision)
        self.assertEqual(workspace.MONITOR_LIBRARY, Path("/usr/local/lib/devbox"))

    def test_installed_command_name_loads_from_the_library(self):
        with tempfile.TemporaryDirectory() as temp:
            installed = Path(temp) / "guest-workspace"
            installed.write_text((SCRIPTS / "workspace.py").read_text())
            with patch.object(workspace, "__file__", str(installed)), \
                    patch.object(workspace, "MONITOR_LIBRARY", SCRIPTS):
                self.assertEqual(workspace.monitor_module("devmon").SCHEMA, 1)
            with patch.object(workspace, "__file__", str(installed)), \
                    patch.object(workspace, "MONITOR_LIBRARY", Path(temp)), \
                    self.assertRaisesRegex(workspace.WorkspaceError, "devup"):
                workspace.monitor_module("devmon")


if __name__ == "__main__":
    unittest.main()
