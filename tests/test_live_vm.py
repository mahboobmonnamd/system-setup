"""Safety and teardown fixtures for the disposable live-VM runner; no VM is started."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("live_vm", ROOT / "tests/live_vm.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


def completed(stdout):
    return subprocess.CompletedProcess([], 0, stdout, b"")


class DisposableRunnerTests(unittest.TestCase):
    def test_fresh_runs_still_require_empty_home_and_resume_requires_owned_instance(self):
        with tempfile.TemporaryDirectory(prefix="dbx-", dir="/tmp") as temp:
            home = Path(temp).resolve()
            self.assertEqual(live.disposable_home(home), home)
            with self.assertRaisesRegex(RuntimeError, "existing owned disposable"):
                live.disposable_home(home, resume=True)
            root = home / ".devbox"
            root.mkdir(mode=0o700)
            (root / "lima/agent").mkdir(parents=True, mode=0o700)
            with self.assertRaisesRegex(RuntimeError, "must be empty"):
                live.disposable_home(home)
            self.assertEqual(live.disposable_home(home, resume=True), home)
            root.chmod(0o755)
            with self.assertRaisesRegex(RuntimeError, "private disposable"):
                live.disposable_home(home, resume=True)

    def test_resume_rejects_symlinked_instance(self):
        with tempfile.TemporaryDirectory(prefix="dbx-", dir="/tmp") as temp:
            home = Path(temp).resolve()
            root = home / ".devbox"
            root.mkdir(mode=0o700)
            (root / "lima").mkdir(mode=0o700)
            (home / "somewhere").mkdir()
            (root / "lima/agent").symlink_to(home / "somewhere", target_is_directory=True)
            with self.assertRaisesRegex(RuntimeError, "existing owned disposable"):
                live.disposable_home(home, resume=True)

    def test_container_cleanup_refuses_to_stop_unknown_running_workloads(self):
        with patch.object(live, "guest", return_value=completed(b"container-id unknown\n")) as guest, \
                patch.object(live, "wait_fixture_idle") as wait:
            with self.assertRaisesRegex(RuntimeError, "left running containers"):
                live.prepare_fixture_stop(["fixture"])
        guest.assert_called_once_with(["fixture"], "podman", "ps", "--format", "{{.ID}} {{.Names}}")
        wait.assert_not_called()

    def test_container_cleanup_stops_only_fixture_podman_service_and_socket_then_checks_idle(self):
        with patch.object(live, "guest", return_value=completed(b"")) as guest, \
                patch.object(live, "wait_fixture_idle") as wait:
            live.prepare_fixture_stop(["fixture"], timeout=360)
        self.assertEqual([call.args for call in guest.call_args_list], [
            (["fixture"], "podman", "ps", "--format", "{{.ID}} {{.Names}}"),
            (["fixture"], "systemctl", "--user", "stop", "podman.socket", "podman.service"),
        ])
        wait.assert_called_once_with(["fixture"], 360)

    def test_idle_wait_retries_read_only_and_reports_remaining_processes(self):
        busy = completed(b'PID  ELAPSED(s)  PROCESS\n101   10          "fixture-worker"\n')
        idle = completed(b"No blocking guest workloads found.\n")
        with patch.object(live, "dev", side_effect=[busy, idle]) as dev, patch.object(live.time, "sleep"):
            live.wait_fixture_idle(["fixture"])
        self.assertEqual([call.args for call in dev.call_args_list],
                         [(["fixture"], "recover"), (["fixture"], "recover")])
        with patch.object(live, "dev", return_value=busy) as dev:
            with self.assertRaisesRegex(RuntimeError, "fixture-worker"):
                live.wait_fixture_idle(["fixture"], timeout=0)
        dev.assert_called_once_with(["fixture"], "recover", timeout=30)


if __name__ == "__main__":
    unittest.main()
