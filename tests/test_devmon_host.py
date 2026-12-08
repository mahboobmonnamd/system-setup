import contextlib
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


devctl = load("devctl_monitor", ROOT / "scripts/devctl")
devmon = devctl.monitor_format()
NOW = int(time.time())
SINCE = devmon.midnight(NOW)


def provider(used, observed, resets=NOW + 3600, output=5, name="claude"):
    return {"id": name, "limits": {"five_hour": devmon.window(used, resets, observed), "weekly": None},
            "tokens_today": {"input": 1, "output": output, "cache_read": 2, "cache_write": 3,
                             "observed_at": observed, "since": SINCE}}


def guest_report(generated=NOW, **changes):
    report = devmon.document("linux-vm", [provider(90, generated - 60)], generated,
                             vm={"cpu_percent": 12.5, "cpus": 4, "memory_used": 1, "memory_total": 2,
                                 "disk_used": 3, "disk_total": 4},
                             workspaces={"projects": 1, "tasks": 2, "active": 1, "containers": 0})
    return {**report, **changes}


terminal = load("devmon_terminal", ROOT / "desktop/macos/status.py")


class TerminalReportTests(unittest.TestCase):
    def test_fresh_stale_unknown_and_guest_status(self):
        merged = devmon.merge([("mac", [provider(25, NOW - 60)]),
                              ("vm", [provider(90, NOW - 2000, name="codex")])], NOW, SINCE)
        report = {"generated_at": NOW, "providers": merged,
                  "guest": {"status": "ok", "vm": {"cpu_percent": 20},
                            "workspaces": {"active": 2, "containers": 0}}}
        output = terminal.format_snapshot(report)
        for expected in ("75% left", "10% left", "stale", "unavailable", "CPU: 20%",
                         "Active workspaces: 2"):
            self.assertIn(expected, output)
        report["guest"] = {"status": "stopped", "last_report_at": NOW - 600}
        output = terminal.format_snapshot(report)
        self.assertIn("VM was not started", output)
        self.assertIn("Last guest observation", output)
        self.assertNotIn("CPU:", output)


class GuestBoundaryTests(unittest.TestCase):
    def test_only_known_numeric_fields_cross_from_the_guest(self):
        hostile = guest_report(note="PRIVATE", vm={"cpu_percent": "PRIVATE", "cpus": True, "path": "/PRIVATE"},
                               workspaces={"tasks": 2, "names": ["PRIVATE"]})
        hostile["providers"][0].update(prompt="PRIVATE")
        hostile["providers"].append({"id": "PRIVATE", "limits": {}})
        clean = devmon.sanitize_guest(hostile, NOW)
        self.assertNotIn("PRIVATE", json.dumps(clean, allow_nan=False))
        self.assertIsNone(clean["vm"]["cpu_percent"])
        self.assertIsNone(clean["vm"]["cpus"])
        self.assertEqual(clean["workspaces"]["tasks"], 2)
        for broken in (None, [], {}, guest_report(schema=2), guest_report(kind="native")):
            with self.assertRaises(ValueError):
                devmon.sanitize_guest(broken, NOW)

    def test_a_wrong_guest_clock_does_not_change_the_age_of_an_observation(self):
        clean = devmon.sanitize_guest(guest_report(generated=NOW - 5000), NOW)
        self.assertEqual(clean["providers"][0]["limits"]["five_hour"]["observed_at"], NOW - 60)

    def test_task_names_cross_only_on_request_and_only_as_plain_ids(self):
        rows = [{"name": "feature-one", "cpu_percent": 4.0, "memory": 10, "extra": "PRIVATE"},
                {"name": "bad name; PRIVATE"}, {"name": 7}]
        report = guest_report(active_tasks=rows)
        self.assertNotIn("active_tasks", devmon.sanitize_guest(report, NOW))
        clean = devmon.sanitize_guest(report, NOW, task_names=True)["active_tasks"]
        self.assertEqual([row["name"] for row in clean], ["feature-one"])
        self.assertNotIn("PRIVATE", json.dumps(clean))

    def test_the_guest_cannot_overflow_readers_or_date_readings_ahead(self):
        hostile = guest_report()
        hostile["providers"][0]["tokens_today"]["cache_read"] = 2 ** 62
        hostile["providers"][0]["limits"]["five_hour"]["observed_at"] = NOW + 200
        clean = devmon.sanitize_guest(hostile, NOW)["providers"][0]
        self.assertIsNone(clean["tokens_today"])
        self.assertEqual(clean["limits"]["five_hour"]["observed_at"], NOW)

    def test_damaged_alert_memory_does_not_stop_refreshing(self):
        memory = {"claude/five_hour": {"resets_at": NOW + 3600, "fired": 5}}
        self.assertEqual(self.alerts(memory, 90), [20])

    def test_newest_limit_wins_and_tokens_add_up(self):
        merged = devmon.merge([("mac", [provider(10, NOW - 600)]), ("vm", [provider(70, NOW - 30)])], NOW, SINCE)
        five = merged[0]["limits"]["five_hour"]
        self.assertEqual((five["source"], five["remaining_percent"], five["state"]), ("vm", 30.0, "fresh"))
        self.assertEqual(merged[0]["limits"]["weekly"], {"state": "unavailable"})
        self.assertEqual((merged[0]["tokens_today"]["output"], merged[0]["tokens_today"]["sources"]),
                         (10, ["mac", "vm"]))
        yesterday = devmon.merge([("mac", [provider(10, NOW)])], NOW, SINCE + 86400)
        self.assertIsNone(yesterday[0]["tokens_today"])

    def alerts(self, memory, used, resets=NOW + 3600, observed=NOW):
        merged = devmon.merge([("mac", [provider(used, observed, resets)])], NOW, SINCE)
        return [alert["threshold"] for alert in devmon.alerts(merged, memory)]

    def test_each_threshold_alerts_once_per_window(self):
        memory = {}
        self.assertEqual(self.alerts(memory, 79), [])
        self.assertEqual(self.alerts(memory, 80), [20])
        self.assertEqual(self.alerts(memory, 85, resets=NOW + 3630), [])
        self.assertEqual(self.alerts(memory, 96), [5])
        self.assertEqual(self.alerts(memory, 99), [])
        self.assertEqual(self.alerts(memory, 97, resets=NOW + 20000), [5])
        self.assertEqual(self.alerts(memory, 98, resets=NOW + 20000), [])

    def test_stale_or_reset_observations_never_alert(self):
        self.assertEqual(self.alerts({}, 99, observed=NOW - devmon.STALE_AFTER - 1), [])
        self.assertEqual(self.alerts({}, 99, resets=NOW - 1), [])


class HostSnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.state = self.base / "support/state.json"
        self.paths = {name: self.base / name for name in ("claude", "codex", "state")}

    def take(self, reply):
        done = subprocess.CompletedProcess([], 0, json.dumps(reply).encode(), b"")
        with patch.object(devmon.subprocess, "run", return_value=done):
            return devmon.host_snapshot(devctl=Path("devctl"), state_file=self.state, now=NOW, paths=self.paths)

    def test_stopped_guest_shows_no_machine_figures_but_keeps_dated_limits(self):
        first = self.take({"status": "ok", "snapshot": guest_report()})
        self.assertEqual(first["guest"]["vm"]["cpus"], 4)
        self.assertEqual([alert["threshold"] for alert in first["alerts"]], [20])
        later = self.take({"status": "stopped"})
        self.assertEqual((later["guest"]["status"], later["guest"]["vm"], later["guest"]["workspaces"]),
                         ("stopped", None, None))
        self.assertEqual(later["providers"][0]["limits"]["five_hour"]["observed_at"], NOW - 60)
        self.assertEqual(later["alerts"], [])

    def test_task_rows_are_shown_but_never_stored(self):
        done = subprocess.CompletedProcess([], 0, json.dumps(
            {"status": "ok", "snapshot": guest_report(active_tasks=[{"name": "secret-task"}])}).encode(), b"")
        with patch.object(devmon.subprocess, "run", return_value=done) as run:
            shown = devmon.host_snapshot(devctl=Path("devctl"), state_file=self.state, now=NOW,
                                         paths=self.paths, task_names=True)
        self.assertEqual(run.call_args.args[0][-1], "--task-names")
        self.assertEqual(shown["guest"]["active_tasks"][0]["name"], "secret-task")
        self.assertNotIn("secret-task", self.state.read_text())

    def test_a_deleted_guest_is_forgotten(self):
        self.take({"status": "ok", "snapshot": guest_report()})
        self.assertEqual(self.take({"status": "not_created"})["providers"], [])
        self.assertEqual(self.take({"status": "stopped"})["providers"], [])

    def test_unreadable_replies_are_unavailable(self):
        for reply in ({"status": "invented"}, {"status": "ok"}, []):
            self.assertEqual(self.take(reply)["guest"]["status"], "unavailable")
        without = devmon.host_snapshot(now=NOW, paths=self.paths)
        self.assertEqual((without["guest"]["status"], without["providers"]), ("not_configured", []))


class ControllerMetricsTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix="dbx-", dir="/tmp")
        self.addCleanup(home.cleanup)
        self.vm = devctl.ManagedVM(Path(home.name))
        for path in (self.vm.root, self.vm.lima_home, self.vm.root / "home"):
            path.mkdir(mode=0o700)

    def ready(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        assets = self.vm.provision_assets()
        devctl.record(self.vm.root / "provision.sha256",
                      self.vm.provision_digest(assets) + " " + self.vm.security_digest(assets))

    def test_polling_starts_nothing_and_takes_no_lock(self):
        self.assertEqual(self.vm.metrics(), {"status": "not_created"})
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "state", return_value="Stopped"), patch.object(self.vm, "lima") as lima:
            self.assertEqual(self.vm.metrics(), {"status": "stopped"})
        lima.assert_not_called()
        with self.vm.lock("metrics"):
            with self.vm.lock("stop"):
                pass

    def test_ready_guest_runs_one_fixed_unprivileged_command(self):
        self.ready()
        done = subprocess.CompletedProcess([], 0, json.dumps(guest_report()).encode(), b"")
        with patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "lima", return_value=done) as lima, \
                patch.object(self.vm, "ready_in_guest", return_value="1001") as admitted, \
                patch.object(self.vm, "prepare_credentials") as credentials, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.vm.dispatch("metrics", [], since=SINCE)
        credentials.assert_not_called()
        admitted.assert_called_once()
        self.assertEqual(lima.call_count, 1)
        command = lima.call_args.args
        self.assertEqual(command[command.index("-u") + 1], "agent")
        self.assertEqual(command[-4:], ("/usr/local/bin/guest-workspace", "metrics", "--since", str(SINCE)))
        self.assertEqual(json.loads(output.getvalue())["status"], "ok")

    def test_monitor_refuses_failed_live_admission(self):
        self.ready()
        with patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "ready_in_guest", side_effect=devctl.HostError("firewall")), \
                patch.object(self.vm, "lima") as lima:
            self.assertEqual(self.vm.metrics(), {"status": "unavailable"})
        lima.assert_not_called()

    def test_outdated_or_failing_guest_is_reported(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "state", return_value="Running"):
            self.assertEqual(self.vm.metrics(), {"status": "needs_provisioning"})
        devctl.record(self.vm.root / "provision.sha256",
                      self.vm.provision_digest(self.vm.provision_assets()))
        for outcome in ({"return_value": subprocess.CompletedProcess([], 0, b"x" * 70000, b"")},
                        {"return_value": subprocess.CompletedProcess([], 0, b"not json", b"")},
                        {"side_effect": subprocess.TimeoutExpired("limactl", 30)}):
            with patch.object(self.vm, "state", return_value="Running"), \
                    patch.object(self.vm, "ready_in_guest", return_value="1001"), \
                    patch.object(self.vm, "lima", **outcome):
                self.assertEqual(self.vm.metrics(), {"status": "unavailable"})


if __name__ == "__main__":
    unittest.main()
