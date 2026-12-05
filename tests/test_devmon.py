import contextlib
import fcntl
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import select
import shlex
import signal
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

    def test_a_provider_without_any_reading_is_hidden(self):
        path = self.paths["codex"] / "sessions/rollout-empty.jsonl"
        lines(path, {"timestamp": stamp(NOW - 5), "type": "event_msg", "payload": {
            "type": "token_count", "info": None, "rate_limits": {"limit_id": "premium"}}})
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
        self.assertEqual(devmon.claude_limits(state, NOW + 1000)["five_hour"]["used_percent"], 35)

    def test_first_sight_of_an_idle_session_is_dated_by_its_last_reply(self):
        state, transcript = self.paths["state"], self.base / "session.jsonl"
        lines(transcript, claude_line("m1", NOW - 7200, 3), {"type": "mode", "timestamp": stamp(NOW)})
        devmon.statusline_record(self.payload(10, 5, "busy"), state, NOW - 60)
        devmon.statusline_record({**self.payload(9, 5, "idle"), "transcript_path": str(transcript)}, state, NOW)
        self.assertEqual(devmon.claude_limits(state)["five_hour"]["used_percent"], 10)
        # Its next reply is a current observation again.
        devmon.statusline_record({**self.payload(12, 9, "idle"), "transcript_path": str(transcript)}, state, NOW)
        self.assertEqual(devmon.claude_limits(state)["five_hour"]["observed_at"], NOW)

    def test_a_reading_of_unknown_age_is_not_dated_now(self):
        transcript = self.base / "long.jsonl"
        lines(transcript, claude_line("m1", NOW - 7200, 3), {"type": "user", "pad": "x" * devmon.TAIL_BYTES})
        payload = {**self.payload(9, 5), "transcript_path": str(transcript)}
        devmon.statusline_record(payload, self.paths["state"], NOW)
        self.assertIsNone(devmon.claude_limits(self.paths["state"])["five_hour"])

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

    def test_absurd_numbers_are_ignored_instead_of_crashing(self):
        huge = 10 ** 400
        self.assertIsNone(devmon.number(huge))
        self.assertIsNone(devmon.window(huge, NOW, NOW))
        self.assertIsNone(devmon.window(1, 2 ** 62, NOW))
        path = self.paths["claude"] / "projects/p/a.jsonl"
        line = claude_line("m1", NOW - 5, 3)
        line["message"]["usage"]["input_tokens"] = huge
        lines(path, line)
        lines(self.paths["codex"] / "sessions/rollout-a.jsonl", codex_line(NOW - 5, 1, primary=huge))
        devmon.providers(self.paths, now=NOW, since=SINCE)
        devmon.statusline_record(self.payload(huge, 1), self.paths["state"], NOW)

    def test_future_dated_records_do_not_hide_real_ones(self):
        path = self.paths["codex"] / "sessions/rollout-a.jsonl"
        lines(path, codex_line(NOW - 50, 1), codex_line(NOW + 86400, 2, primary=1))
        os.utime(path, (NOW, NOW))
        self.assertEqual(devmon.codex_limits(self.paths["codex"], NOW)["five_hour"]["observed_at"], NOW - 50)
        self.assertEqual(devmon.codex_tokens(self.paths["codex"], SINCE, devmon.LineCache())["output"], 50)

    def test_a_pipe_in_place_of_a_session_file_does_not_block(self):
        self.paths["claude"].mkdir()
        os.mkfifo(self.paths["claude"] / "pipe")
        self.assertIsNone(devmon.LineCache().read(self.paths["claude"] / "pipe", b"x", None, dict))
        self.assertEqual(devmon.tail_lines(self.paths["claude"] / "pipe"), [])

    def test_statusline_command_survives_bad_input(self):
        result = subprocess.run([sys.executable, "-B", SCRIPTS / "workspace.py", "--root", self.base / "none",
                                 "statusline"], input="not json", text=True, capture_output=True,
                                env={**os.environ, "HOME": str(self.base)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.base / "none").exists())


class StatusLineSetupTests(Temporary):
    def setup_line(self, **options):
        return devmon.configure_statusline("ws statusline", paths=self.paths, **options)

    def settings(self):
        return json.loads((self.paths["claude"] / "settings.json").read_text())

    def test_adds_only_the_status_line_and_removes_only_ours(self):
        self.paths["claude"].mkdir()
        path = self.paths["claude"] / "settings.json"
        path.write_text('{"model": "sonnet"}')
        path.chmod(0o640)
        self.setup_line()
        self.assertEqual(self.settings(), {"model": "sonnet", "statusLine": {
            "type": "command", "command": "ws statusline"}})
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.setup_line(remove=True)
        self.assertEqual(self.settings(), {"model": "sonnet"})

    def test_creates_missing_settings(self):
        self.setup_line()
        self.assertEqual((self.paths["claude"] / "settings.json").stat().st_mode & 0o777, 0o600)

    def test_your_status_line_broken_json_and_links_are_kept(self):
        self.paths["claude"].mkdir()
        path = self.paths["claude"] / "settings.json"
        for text in ('{"statusLine": {"type": "command", "command": "mine"}}', "{broken", "[]"):
            path.write_text(text)
            self.assertIn("kept", self.setup_line())
            self.setup_line(remove=True)
            self.assertEqual(path.read_text(), text)
        path.unlink()
        target = self.base / "dotfiles.json"
        target.write_text("{}")
        path.symlink_to(target)
        self.assertIn("link", self.setup_line())
        self.assertEqual(target.read_text(), "{}")

    def test_pipes_and_unfaithful_json_are_left_alone_without_blocking(self):
        self.paths["claude"].mkdir()
        path = self.paths["claude"] / "settings.json"
        os.mkfifo(path)
        with self.assertRaises(OSError):
            self.setup_line()
        path.unlink()
        for text in ('{"a": 1e400}', '{"a": NaN}', '{"a": 1, "a": 2}'):
            path.write_text(text)
            self.assertIn("kept", self.setup_line())
            self.assertEqual(path.read_text(), text)
        path.write_text('{"name": "café"}', encoding="utf-8")
        self.setup_line()
        self.assertIn("café", path.read_text(encoding="utf-8"))
        os.link(path, self.base / "second")
        self.assertIn("hard linked", self.setup_line(remove=True))

    def test_a_script_path_with_spaces_and_quotes_gives_a_working_command(self):
        folder = self.base / "o'brien apps"
        folder.mkdir()
        script = folder / "devmon.py"
        script.write_text("")
        env = {**os.environ, "HOME": str(self.base), "CLAUDE_CONFIG_DIR": str(self.paths["claude"])}
        subprocess.run([sys.executable, "-B", SCRIPTS / "devmon.py", "configure-statusline", "--script", script],
                       check=True, env=env, capture_output=True)
        command = self.settings()["statusLine"]["command"]
        self.assertEqual(shlex.split(command), ["/usr/bin/python3", "-I", str(script), "statusline"])

    def test_the_offer_is_made_once_even_when_your_status_line_is_kept(self):
        self.paths["claude"].mkdir()
        path = self.paths["claude"] / "settings.json"
        path.write_text('{"statusLine": {"command": "mine"}}')
        self.setup_line(once=True)
        path.write_text("{}")
        self.setup_line(once=True)
        self.assertEqual(self.settings(), {})

    def test_a_deleted_status_line_is_not_offered_again(self):
        self.setup_line(once=True)
        (self.paths["claude"] / "settings.json").write_text("{}")
        self.setup_line(once=True)
        self.assertEqual(self.settings(), {})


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
        self.assertGreater(storage.sizes[("alpha", "checkout")][0], 0)
        self.assertEqual(storage.sizes[("alpha", "cache")], (0, True))

    def test_unreadable_trees_are_shown_as_a_lower_bound(self):
        if os.getuid() == 0:
            self.skipTest("root reads everything")
        locked = self.root / "alpha/checkout/locked"
        locked.mkdir()
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        storage = top.Storage(workspace, self.root)
        storage.measure()
        self.assertFalse(storage.sizes[("alpha", "checkout")][1])
        text = "\n".join(top.render(self.collect(), storage, [], devmon, NOW))
        self.assertIn("≥", text)

    def test_hostile_git_files_are_not_followed_or_read_whole(self):
        git = self.root / "alpha/checkout/.git/config"
        git.unlink()
        os.mkfifo(git)
        self.assertEqual(top.project_of(self.root / "alpha/checkout", self.root), (None, None))
        git.unlink()
        git.write_text("#" * top.GIT_FILE_LIMIT + '\n[remote "origin"]\n url = https://x/late.git\n')
        self.assertEqual(top.project_of(self.root / "alpha/checkout", self.root), (None, "clone"))

    def test_containers_are_named_and_podman_is_asked_once(self):
        system = FakeSystem(self.base, self.units)
        calls = []
        system.container_names = lambda: calls.append(1) or {"ab" * 6: "postgres-dev"}
        collector = top.Collector(workspace, self.root, system, with_names=True)
        collector.sample()
        snapshot = collector.sample()
        self.assertEqual((snapshot["containers"][0]["name"], len(calls)), ("postgres-dev", 1))
        self.assertIn("postgres-dev", "\n".join(top.render(snapshot, None, [], devmon, NOW)))

    def test_a_failing_podman_is_not_asked_on_every_refresh(self):
        system = FakeSystem(self.base, self.units)
        calls = []
        system.container_names = lambda: calls.append(1)
        collector = top.Collector(workspace, self.root, system, with_names=True)
        for _ in range(3):
            collector.sample()
        self.assertEqual(len(calls), 1)
        system.now += top.NAME_RETRY
        collector.sample()
        self.assertEqual(len(calls), 2)

    def test_warning_agrees_with_the_displayed_figure(self):
        found = [{"id": "claude", "tokens_today": None, "limits": {
            "five_hour": devmon.window(94.6, NOW + 600, NOW), "weekly": devmon.window(79.5, NOW + 600, NOW)}}]
        five, week = top.usage_lines(devmon, found, NOW)[:2]
        self.assertTrue("5% left" in five and "at or below 5%" in five, five)
        self.assertTrue("20% left" in week and "at or below 20%" in week, week)

    def test_totals_never_ask_podman_and_list_tasks_only_on_request(self):
        system = FakeSystem(self.base, self.units)
        system.container_names = lambda: self.fail("podman was asked")
        with patch.object(devmon, "providers", return_value=[]):
            report = top.aggregate(workspace, devmon, self.root, system=system, pause=0, task_names=True)
        self.assertEqual([task["name"] for task in report["active_tasks"]], ["alpha"])
        self.assertNotIn("beta", json.dumps(report))

    def test_meters_warn_in_text_and_colour_does_not_change_the_text(self):
        found = [{"id": "claude", "tokens_today": None, "limits": {
            "five_hour": devmon.window(96, NOW + 600, NOW), "weekly": devmon.window(85, NOW + 600, NOW)}}]
        plain = top.usage_lines(devmon, found, NOW)
        self.assertIn("4% left", plain[0])
        self.assertIn("at or below 5%", plain[0])
        self.assertIn("at or below 20%", plain[1])
        painted = top.colorize(plain)
        self.assertIn("\x1b[31m", painted[0])
        self.assertIn("\x1b[33m", painted[1])
        self.assertEqual([re.sub(r"\x1b\[[0-9;]*m", "", line) for line in painted], plain)

    def test_unlimited_containers_say_none(self):
        row = next(line for line in top.render(self.collect(), None, [], devmon, NOW) if "ab" * 6 in line)
        self.assertTrue(row.endswith("none"), row)


class LiveTerminalTests(unittest.TestCase):
    def run_top(self, action):
        import pty
        with tempfile.TemporaryDirectory() as temp:
            pid, terminal = pty.fork()
            if pid == 0:
                os.environ.update(HOME=temp, XDG_RUNTIME_DIR="/nonexistent")
                os.execv(sys.executable, [sys.executable, "-B", str(SCRIPTS / "workspace.py"), "--root",
                                          temp + "/none", "top", "--interval", "600", "--no-storage"])
            output, deadline, acted, status = b"", time.monotonic() + 15, False, None
            while time.monotonic() < deadline and status is None:
                if select.select([terminal], [], [], 0.05)[0]:
                    try:
                        output += os.read(terminal, 65536)
                    except OSError:
                        pass
                if not acted and b"Linux workspace monitor" in output:
                    acted = True
                    action(pid, terminal)
                done, code = os.waitpid(pid, os.WNOHANG)
                status = code if done else None
            if status is None:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
            try:
                while select.select([terminal], [], [], 0.05)[0]:
                    chunk = os.read(terminal, 65536)
                    if not chunk:
                        break
                    output += chunk
            except OSError:
                pass
            os.close(terminal)
            return status, output

    def setUp(self):
        if not os.path.exists("/proc/stat"):
            self.skipTest("Linux only")

    def test_keys_do_not_shorten_the_interval_and_q_restores_the_terminal(self):
        def type_keys(_, terminal):
            os.write(terminal, b"abc\x1b[A")
            time.sleep(0.5)
            os.write(terminal, b"q")
        status, output = self.run_top(type_keys)
        self.assertEqual(status, 0, output)
        self.assertEqual(output.count(b"Linux workspace monitor"), 1)
        self.assertIn(b"\x1b[?1049l", output)

    def test_a_signal_ends_a_long_wait_at_once(self):
        status, output = self.run_top(lambda pid, _: os.kill(pid, signal.SIGTERM))
        self.assertEqual(status, 0, output)
        self.assertIn(b"\x1b[?1049l", output)


class PackagingTests(unittest.TestCase):
    def test_guest_provisioning_ships_both_monitor_modules(self):
        controller = (SCRIPTS / "devctl").read_text()
        provision = (SCRIPTS.parent / "vm/provision.sh").read_text()
        for name in ("devmon.py", "devmon_top.py"):
            self.assertIn(f'"{name}": REPO / "scripts/{name}"', controller)
            self.assertIn(f'"$assets/{name}"', provision)
        self.assertEqual(workspace.MONITOR_LIBRARY, Path("/usr/local/lib/devbox"))
        self.assertIn("configure-statusline \\\n  --once --command '/usr/local/bin/ws statusline'", provision)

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
