import contextlib
import gzip
import importlib.machinery
import io
import json
import importlib.util
import os
import re
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("devctl", str(ROOT / "scripts/devctl"))
spec = importlib.util.spec_from_loader(loader.name, loader)
devctl = importlib.util.module_from_spec(spec)
loader.exec_module(devctl)


class HostPolicyTests(unittest.TestCase):
    def setUp(self):
        # Tests must not depend on running inside a seyal pane.
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in ("SEYAL_PANE", "SEYAL_SESSION"):
            os.environ.pop(name, None)
        # Darwin's per-user TMPDIR may exceed the Lima Unix socket limit.
        # Use a short private fixture path; leave the production guard active.
        home = tempfile.TemporaryDirectory(prefix="dbx-", dir="/tmp")
        self.addCleanup(home.cleanup)
        self.vm = devctl.ManagedVM(Path(home.name))
        self.scratch = Path(home.name)
        for path in (self.vm.root, self.vm.lima_home, self.vm.root / "home"):
            path.mkdir(mode=0o700)

    def test_missing_rosetta_is_reported_before_lima_tries_to_install_it(self):
        version = subprocess.CompletedProcess(["limactl"], 0, b"limactl version 2.3.0\n", b"")
        with patch.object(self.vm, "lima", return_value=version):
            with patch.object(devctl, "ROSETTA_RUNTIME", Path("/nonexistent/libRosettaRuntime")), \
                    self.assertRaisesRegex(devctl.HostError, "softwareupdate --install-rosetta"):
                self.vm.require_lima_version()
            with patch.object(devctl, "ROSETTA_RUNTIME", Path(__file__)):
                self.vm.require_lima_version()

    def test_template_enables_only_the_translation_share(self):
        template = (ROOT / "vm/lima.yaml").read_text()
        self.assertRegex(template, r"rosetta:\n      enabled: true\n      binfmt: false")
        self.assertIn("mounts: []", template)

    def test_shared_mode_is_explicit_and_mounts_developer_read_write(self):
        self.assertEqual(self.vm.workspace_mode(), "isolated")
        self.vm.select_workspace_mode("shared")
        self.assertEqual(self.vm.shared_path, self.scratch.resolve() / "Developer" / "Developer-vm")
        template = self.vm.template_bytes()
        self.assertIn(b"plain: false", template)
        self.assertIn(b"mountType: virtiofs", template)
        self.assertIn(b"/mnt/devbox-shared", template)
        self.assertIn(str(self.vm.shared_path).encode(), template)
        self.assertIn(b"    writable: true", template)
        self.assertIn(b"guestIPMustBeZero: false", template)
        self.assertIn(b"ignore: true", template)
        expected = "lima-" + devctl.digest(os.fsencode(str(self.vm.shared_path) + ":/mnt/devbox-shared"))[:16]
        self.assertEqual(self.vm.shared_mount_tag(), expected)
        self.assertIn(f"expected_tag={expected}", self.vm.admission_check())
        self.assertNotIn("mount0", self.vm.admission_check())
        self.assertEqual(self.vm.provision_assets()["shared-mount-tag"], (expected + "\n").encode())
        self.vm.instance_dir.mkdir()
        with self.assertRaises(devctl.HostError):
            self.vm.select_workspace_mode("isolated")

    def test_shared_mount_admission_rejects_wrong_tag_ro_and_extra_mount(self):
        self.vm.select_workspace_mode("shared")
        tag = self.vm.shared_mount_tag()
        data = self.scratch / "mount-fixture"
        data.mkdir()
        share = data / "share"
        share.mkdir()
        (share / ".devbox-workspaces").mkdir()
        (data / "Developer").symlink_to(share)
        (data / "workspace-mode").write_text("shared\n")
        (data / "shared-mount-tag").write_text(tag + "\n")
        tools = data / "bin"
        tools.mkdir()
        helpers = {
            "stat": "echo 0:0:644",
            "sudo": 'shift 4; exec "$@"',
            "findmnt": r'''
case "$*" in
  *SOURCE,FSTYPE) echo "$FIXTURE_TAG virtiofs";;
  *SOURCE,TARGET) printf '%s\n' "$FIXTURE_TAG $FIXTURE_SHARE" "vz-rosetta /run/devbox-rosetta";
    if test "$FIXTURE_EXTRA" = yes; then echo "other /unexpected"; fi;;
  *OPTIONS) case "$*" in */run/devbox-rosetta*) echo "$FIXTURE_ROSETTA";; *) echo "$FIXTURE_OPTIONS";; esac;;
  *) exit 1;;
esac
''',
        }
        for name, script in helpers.items():
            helper = tools / name
            helper.write_text("#!/bin/sh\n" + script + "\n")
            helper.chmod(0o700)
        shell = ("set -euo pipefail\n" + devctl.SHARED_ADMISSION
                 .replace("__EXPECTED_SHARED_TAG__", tag)
                 .replace("/var/lib/devbox", str(data))
                 .replace("/mnt/devbox-shared", str(share))
                 .replace("/home/agent/Developer", str(data / "Developer"))
                 .replace("/Users", str(data / "not-users"))
                 .replace("/Volumes", str(data / "not-volumes"))
                 .replace("/run/host-services/ssh-auth.sock", str(data / "not-socket")))
        for found, options, extra, rosetta, ok in ((tag, "rw,nosuid", "no", "ro,nosuid", True),
                                                   ("mount0", "rw", "no", "ro", False),
                                                   (tag, "ro", "no", "ro", False),
                                                   (tag, "rw", "yes", "ro", False),
                                                   (tag, "rw", "no", "rw", False)):
            with self.subTest(found=found, options=options, extra=extra):
                result = subprocess.run(["/bin/bash", "-c", shell], capture_output=True, env={
                    "PATH": f"{tools}:/usr/bin:/bin", "FIXTURE_TAG": found,
                    "FIXTURE_SHARE": str(share), "FIXTURE_OPTIONS": options, "FIXTURE_EXTRA": extra,
                    "FIXTURE_ROSETTA": rosetta,
                })
                self.assertEqual(result.returncode == 0, ok, result.stderr)

    def test_shared_host_path_refuses_missing_or_symlinked_checkout(self):
        self.vm.select_workspace_mode("shared")
        checkout = self.vm.shared_path / ".devbox-workspaces/task/checkout"
        checkout.mkdir(parents=True)
        self.assertEqual(self.vm.shared_host_path("task"), checkout)
        checkout.rmdir()
        checkout.symlink_to(self.scratch)
        with self.assertRaises(devctl.HostError):
            self.vm.shared_host_path("task")

    def test_shared_configuration_drift_refused(self):
        self.vm.select_workspace_mode("shared")
        self.vm.instance_dir.mkdir()
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(self.vm.template_bytes())
        devctl.record(self.vm.root / "shared-config.sha256", self.vm.shared_config_digest())
        self.vm.require_shared_config()
        config.write_text("unexpected")
        with self.assertRaisesRegex(devctl.HostError, "configuration changed"):
            self.vm.require_shared_config()

    def test_shared_path_rejects_symlink(self):
        self.vm.shared_path.parent.mkdir()
        self.vm.shared_path.symlink_to(self.scratch)
        with self.assertRaises(devctl.HostError):
            self.vm.select_workspace_mode("shared")

    def test_shared_path_rejects_provisioning_checkout_inside_developer(self):
        checkout = self.vm.shared_path / "system-setup"
        checkout.mkdir(parents=True)
        with patch.object(devctl, "REPO", checkout), self.assertRaisesRegex(
            devctl.HostError, "trusted setup checkout outside"
        ):
            self.vm.select_workspace_mode("shared")

    def test_shared_mode_rejects_shell_config_linked_into_developer(self):
        self.vm.shared_path.mkdir(parents=True)
        linked = self.vm.shared_path / "zshrc"
        linked.touch()
        for name, target in ((".zshrc", linked),
                             (".config/zsh/env.local.zsh", self.vm.shared_path / "missing" / "env.local.zsh")):
            with self.subTest(name=name):
                config = self.scratch / name
                config.parent.mkdir(parents=True, exist_ok=True)
                config.symlink_to(target)
                with self.assertRaisesRegex(devctl.HostError, "Relink"):
                    self.vm.select_workspace_mode("shared")
                config.unlink()

    def test_force_stop_ends_a_runaway_session_and_ordinary_stop_refuses(self):
        with self.vm.lock("shell"):
            with self.assertRaisesRegex(devctl.HostError, "stop --force"):
                with self.vm.lock("stop"):
                    pass
            with self.vm.lock("stop", force=True):
                with self.assertRaisesRegex(devctl.HostError, "active"):
                    with self.vm.lock("up"):
                        pass
        self.assertTrue(devctl.parse_args(["stop", "--force"]).force)
        self.assertFalse(devctl.parse_args(["stop"]).force)

    def test_status_and_forced_stop_stay_available_while_up_holds_the_lock(self):
        with self.vm.lock("up"):
            with self.vm.lock("status"):
                pass
            with self.vm.lock("stop", force=True):
                pass
            for action in ("stop", "shell"):
                with self.subTest(action=action), self.assertRaisesRegex(devctl.HostError, "active"):
                    with self.vm.lock(action):
                        pass

    def test_devshell_reuses_ready_guest_while_another_session_is_open(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with self.vm.lock("shell"), patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(self.vm, "up") as up, patch.object(self.vm, "dispatch", return_value=7) as dispatch:
            self.assertEqual(self.vm.enter_shell(), 7)
        up.assert_not_called()
        dispatch.assert_called_once_with("shell", [], admitted_uid="1001")

    def test_devshell_creates_guest_before_admission(self):
        with patch.object(self.vm, "up") as up, patch.object(self.vm, "dispatch", return_value=0) as dispatch:
            self.assertEqual(self.vm.enter_shell(), 0)
        up.assert_called_once_with()
        dispatch.assert_called_once_with("shell", [])

    def test_devshell_requires_explicit_maintenance_when_running(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "require_ready", side_effect=devctl.HostError("security update pending")), \
                patch.object(self.vm, "up") as up, patch.object(self.vm, "dispatch") as dispatch:
            with self.assertRaisesRegex(devctl.HostError, "security update pending"):
                self.vm.enter_shell()
            up.assert_not_called()
            dispatch.assert_not_called()

    def test_devshell_never_updates_over_active_session(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with self.vm.lock("shell"), patch.object(self.vm, "require_ready", side_effect=devctl.GuestNotRunning("stopped")), \
                patch.object(self.vm, "up") as up, patch.object(self.vm, "dispatch") as dispatch, \
                patch.object(self.vm, "report_blocking_sessions") as report:
            with self.assertRaisesRegex(devctl.HostError, "No sessions were terminated"):
                self.vm.enter_shell()
        up.assert_not_called()
        dispatch.assert_not_called()
        report.assert_called_once_with()

    def test_devshell_does_not_enter_after_failed_startup(self):
        with patch.object(self.vm, "up", side_effect=devctl.HostError("provision failed")), \
                patch.object(self.vm, "dispatch") as dispatch:
            with self.assertRaisesRegex(devctl.HostError, "provision failed"):
                self.vm.enter_shell()
        dispatch.assert_not_called()

    def test_status_takes_no_lock_even_while_a_session_runs(self):
        with self.vm.lock("shell"), self.vm.lock("status"):
            pass

    def test_force_stop_kills_an_unresponsive_guest(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        states = iter(["Stopped"])
        calls = []

        def lima(*args, **kwargs):
            calls.append(args)
            if args[:1] == ("list",):
                return subprocess.CompletedProcess(args, 0, b'{"name":"agent","status":"%s"}\n'
                                                   % next(states).encode(), b"")
            if args == ("stop", "agent"):
                raise subprocess.CalledProcessError(1, ["limactl", "stop"])
            return subprocess.CompletedProcess(args, 0, b"", b"")

        with patch.object(self.vm, "lima", side_effect=lima), contextlib.redirect_stdout(io.StringIO()):
            with self.vm.lock("stop", force=True):
                self.vm.stop(force=True)
        self.assertIn(("stop", "--force", "agent"), calls)
        self.assertEqual(calls[-1][:1], ("list",))

    def test_force_stop_succeeds_while_a_hung_up_still_holds_the_session_lock(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        calls = []

        def lima(*args, **kwargs):
            calls.append(args)
            if args[:1] == ("list",):
                return subprocess.CompletedProcess(args, 0, b'{"name":"agent","status":"Stopped"}\n', b"")
            return subprocess.CompletedProcess(args, 0, b"", b"")

        clock = iter(range(0, 1000, 10))
        out, err = io.StringIO(), io.StringIO()
        with self.vm.lock("up"), patch.object(self.vm, "lima", side_effect=lima), \
                patch.object(devctl.time, "monotonic", side_effect=lambda: next(clock)), \
                patch.object(devctl.time, "sleep"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with self.vm.lock("stop", force=True):
                self.vm.stop(force=True)
        self.assertIn(("stop", "agent"), calls)
        self.assertIn("stopped", out.getvalue())
        self.assertIn("another devctl operation is still running", err.getvalue())

    def test_run_attaches_a_terminal_to_a_leased_task_only(self):
        parsed = devctl.parse_args(["run", "feature", "--", "claude", "--resume"])
        self.assertEqual((parsed.task, parsed.args), ("feature", ["claude", "--resume"]))
        for bad in (["run", "../x", "--", "true"], ["run", "feature", "true"], ["run", "feature", "--"]):
            with self.subTest(bad=bad), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                devctl.parse_args(bad)
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(self.vm, "sync_clock"), patch.object(self.vm, "prepare_credentials"), \
                patch.object(self.vm, "run_agent", return_value=7) as run_agent:
            self.assertEqual(self.vm.dispatch("run", ["claude"], task="feature"), 7)
        run_agent.assert_called_once_with(
            ["/usr/local/bin/guest-workspace", "run", "feature", "--", "claude"], "1001", interactive=True)

    def test_credential_refresh_uses_shared_admission_without_opening_shell(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with self.vm.lock("shell"), self.vm.lock("credentials"), \
                patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "require_ready", return_value="1001") as ready, \
                patch.object(self.vm, "prepare_credentials", return_value=2) as refresh, \
                patch.object(self.vm, "run_agent") as run, \
                patch.object(self.vm, "up") as up, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.vm.dispatch("credentials", ["refresh", "24"]), 0)
        ready.assert_called_once_with(allow_pending=True)
        refresh.assert_called_once_with("1001", 24)
        run.assert_not_called()
        up.assert_not_called()
        self.assertIn("24 hours", output.getvalue())

    def test_credential_refresh_validates_override_and_sends_secret_only_on_stdin(self):
        profiles = {"fixture": {"username": "fixture", "token": "github_pat_SYNTHETIC"}}
        with patch.object(devctl, "credential_profiles", return_value=(profiles, None)), \
                patch.object(self.vm, "lima") as lima:
            self.assertEqual(self.vm.prepare_credentials("1001", 48), 1)
            self.assertIn("--cache-hours", lima.call_args.args)
            self.assertIn("48", lima.call_args.args)
            self.assertNotIn("github_pat_SYNTHETIC", str(lima.call_args.args))
            self.assertEqual(json.loads(lima.call_args.kwargs["input_bytes"]), profiles)
            self.vm.prepare_credentials("1001")
            self.assertNotIn("--cache-hours", lima.call_args.args)
        self.assertEqual(devctl.parse_args(["credentials", "refresh", "--cache-hours", "48"]).args,
                         ["refresh", "48"])
        for args in (["credentials", "refresh", "--cache-hours", "0"],
                     ["credentials", "refresh", "--cache-hours", "721"],
                     ["credentials", "clear", "--cache-hours", "24"],
                     ["credentials", "refresh", "owner"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                devctl.parse_args(args)

    def test_archive_writes_a_private_verified_file_and_never_overwrites(self):
        destination = self.scratch / "task.tar.gz"
        payload = gzip.compress(b"synthetic checkout")

        def stream(data, status):
            def run(args, uid, output, input_bytes):
                # The reviewed host exporter runs even if the installed guest copy is older.
                self.assertEqual(args[:4], ["/usr/bin/python3", "-I", "-", "export"])
                self.assertEqual(input_bytes, devctl.ASSETS["workspace.py"].read_bytes())
                output.write(data)
                return status
            return run

        with patch.object(self.vm, "stream_agent", side_effect=stream(payload, 0)), \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            self.vm.archive("task", destination, "1001")
        self.assertEqual(destination.read_bytes(), payload)
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        self.assertIn(devctl.digest(payload), printed.getvalue())
        with self.assertRaises(FileExistsError):
            self.vm.archive("task", destination, "1001")
        self.assertEqual(destination.read_bytes(), payload)
        for name, data, status in (("failed", payload, 1), ("truncated", payload[:-6], 0), ("empty", b"", 0)):
            with self.subTest(name=name), patch.object(self.vm, "stream_agent", side_effect=stream(data, status)):
                with self.assertRaisesRegex(devctl.HostError, "archive"):
                    self.vm.archive("task", self.scratch / name, "1001")
                self.assertFalse((self.scratch / name).exists())

    def test_pull_file_preserves_bytes_and_never_overwrites(self):
        destination = self.scratch / "generated.pdf"
        payload = b"\x00binary\xff"
        def stream(args, uid, output, input_bytes):
            self.assertEqual(args[-1], "/home/agent/Developer/report.pdf")
            self.assertEqual(uid, "1001")
            output.write(payload)
            return 0
        with patch.object(self.vm, "stream_agent", side_effect=stream):
            self.vm.pull("/home/agent/Developer/report.pdf", destination, "1001")
            with self.assertRaises(FileExistsError):
                self.vm.pull("/home/agent/Developer/report.pdf", destination, "1001")
        self.assertEqual(destination.read_bytes(), payload)
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        failed = self.scratch / "failed"
        with patch.object(self.vm, "stream_agent", return_value=1):
            with self.assertRaisesRegex(devctl.HostError, "transfer failed"):
                self.vm.pull("/home/agent/file", failed, "1001")
        self.assertFalse(failed.exists())
        self.assertFalse(failed.with_name("failed.partial").exists())

    def test_pull_dir_requires_idle_and_absolute_path(self):
        with self.vm.lock("exec"), self.assertRaises(devctl.HostError):
            with self.vm.lock("pull-dir"):
                self.fail("directory transfer admitted concurrent writer")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            devctl.parse_args(["pull-file", "relative", "out"])
        parsed = devctl.parse_args(["pull-dir", "/home/agent/Developer/project", "out.tgz"])
        self.assertEqual(parsed.args, ["/home/agent/Developer/project"])

    def test_sessions_cannot_start_while_a_forced_stop_runs(self):
        with self.vm.lock("stop", force=True):
            with self.assertRaisesRegex(devctl.HostError, "active"):
                with self.vm.lock("run"):
                    pass

    def test_multiplexer_settings_do_not_force_reprovisioning(self):
        base = {"provision.sh": b"a", "herdr.toml": b"one"}
        self.assertEqual(self.vm.provision_digest(base), self.vm.provision_digest({**base, "herdr.toml": b"two"}))
        self.assertNotEqual(self.vm.provision_digest(base), self.vm.provision_digest({**base, "provision.sh": b"b"}))

    def test_archive_works_on_a_running_guest_that_needs_reprovisioning(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "require_ready", side_effect=devctl.HostError("provision")), \
                patch.object(self.vm, "guest_maintenance") as maintenance, \
                patch.object(self.vm, "archive") as archive, \
                patch.object(self.vm, "agent_uid", return_value="1001"):
            self.vm.dispatch("archive", [], task="task", destination=Path("/x"))
        archive.assert_called_once_with("task", Path("/x"), "1001")
        maintenance.assert_called_once_with()

    def test_archive_refuses_concurrent_host_writer_and_guest_workload(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        for action in ("archive", "archive-all"):
            with self.vm.lock("exec"), self.assertRaises(devctl.HostError):
                with self.vm.lock(action):
                    self.fail("archive admitted concurrent writer")
            with patch.object(self.vm, "prepare_layout"), \
                    patch.object(self.vm, "state", return_value="Running"), \
                    patch.object(self.vm, "guest_maintenance", side_effect=devctl.HostError("busy")), \
                    patch.object(self.vm, "archive") as archive:
                with self.assertRaisesRegex(devctl.HostError, "busy"):
                    self.vm.dispatch(action, [], task="task")
                archive.assert_not_called()

    def test_interrupted_creation_preserves_existing_instance(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "lima") as lima:
            self.vm.check_unfinished_creation()
        lima.assert_not_called()
        journal = self.vm.root / "creating"
        journal.write_text("agent\n")
        journal.chmod(0o600)
        with patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "nothing was deleted"):
                self.vm.check_unfinished_creation()
        lima.assert_not_called()
        self.assertTrue(journal.exists())

    def test_creation_stays_journalled_until_lima_finishes(self):
        failure = subprocess.CalledProcessError(1, ["limactl", "create"])
        with patch.object(self.vm, "lima", side_effect=failure), \
                self.assertRaises(subprocess.CalledProcessError):
            self.vm.create({"cpus": 5, "memory": 12, "disk": 90})
        self.assertTrue((self.vm.root / "creating").exists())
        with patch.object(self.vm, "lima") as lima:
            self.vm.create({"cpus": 5, "memory": 12, "disk": 90})
        self.assertEqual(lima.call_args.args, ("create", "--tty=false", "--name", "agent",
                                              "--cpus=5", "--memory=12", "--disk=90", "-"))
        self.assertEqual(lima.call_args.kwargs["input_bytes"], (ROOT / "vm/lima.yaml").read_bytes())
        self.assertFalse((self.vm.root / "creating").exists())

    def test_host_state_must_be_private(self):
        for mode in (0o750, 0o705):
            with self.subTest(mode=mode):
                self.vm.root.chmod(mode)
                with self.assertRaisesRegex(devctl.HostError, "permissions"):
                    with self.vm.lock("status"):
                        pass
        self.vm.root.chmod(0o700)

    def test_host_reserves_space_in_addition_to_disk_growth(self):
        with patch.object(devctl.shutil, "disk_usage") as disk_usage:
            requested = 90 * devctl.GIB
            disk_usage.return_value.free = requested + devctl.HOST_DISK_RESERVE_GIB * devctl.GIB - 1
            with self.assertRaisesRegex(devctl.HostError, "110 GiB"):
                self.vm.require_headroom(requested)
            disk_usage.return_value.free += 1
            self.vm.require_headroom(requested)

    def test_legacy_instance_is_not_admitted_with_new_template(self):
        self.vm.require_template()
        changed = self.scratch / "new-lima.yaml"
        changed.write_bytes(self.vm.template.read_bytes() + b"\n# changed")
        self.vm.template = changed
        with self.assertRaisesRegex(devctl.HostError, "template changed"):
            self.vm.require_template()
        self.assertFalse((self.vm.root / "lima-template.sha256").exists())

    def test_hardware_recommendation_for_24_gib_mac_and_one_tb_ssd(self):
        from types import SimpleNamespace
        disk = SimpleNamespace(total=931 * devctl.GIB, free=550 * devctl.GIB)
        self.assertEqual(self.vm.recommended_size(10, 24 * devctl.GIB, disk),
                         {"cpus": 5, "memory": 12, "disk": 200})
        smaller = SimpleNamespace(total=476 * devctl.GIB, free=300 * devctl.GIB)
        self.assertEqual(self.vm.recommended_size(8, 16 * devctl.GIB, smaller),
                         {"cpus": 4, "memory": 8, "disk": 100})
        larger = SimpleNamespace(total=1863 * devctl.GIB, free=1000 * devctl.GIB)
        self.assertEqual(self.vm.recommended_size(10, 24 * devctl.GIB, larger)["disk"], 200)
        disk.free = 77 * devctl.GIB
        self.assertEqual(self.vm.recommended_size(8, 16 * devctl.GIB, disk),
                         {"cpus": 4, "memory": 8, "disk": 50})

    def test_auto_resize_applies_200_only_to_stopped_guest_and_never_shrinks(self):
        from types import SimpleNamespace
        filesystem = SimpleNamespace(total=931 * devctl.GIB, free=550 * devctl.GIB)
        before = {"status": "Stopped", "cpus": 5, "memory": 12 * devctl.GIB, "disk": 90 * devctl.GIB}
        after = {**before, "disk": 200 * devctl.GIB}
        with patch.object(self.vm, "instance_info", side_effect=[before, after]), \
                patch.object(self.vm, "host_capacity", return_value=(10, 24 * devctl.GIB, filesystem)), \
                patch.object(self.vm, "require_lima_version"), \
                patch.object(self.vm, "require_headroom") as space, patch.object(self.vm, "lima") as lima:
            self.vm.resize({}, True)
        lima.assert_called_once_with("edit", "--tty=false", "--start=false", "--disk=200", "agent")
        space.assert_called_once_with(110 * devctl.GIB)
        larger = {**after, "disk": 250 * devctl.GIB}
        with patch.object(self.vm, "instance_info", return_value=larger), \
                patch.object(self.vm, "host_capacity", return_value=(10, 24 * devctl.GIB, filesystem)), \
                patch.object(self.vm, "lima") as lima:
            self.vm.resize({}, True)
        lima.assert_not_called()

    def test_resize_refuses_running_vm_without_touching_limactl(self):
        with patch.object(self.vm, "instance_info", return_value={"status": "Running"}), \
                patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "requires a stopped guest"):
                self.vm.resize({"memory": 12}, False)
        lima.assert_not_called()

    def test_running_guest_overrides_are_never_applied_by_up(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(devctl.os, "access", return_value=True), patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "only for first creation"):
                self.vm.up({"memory": 12})
        lima.assert_not_called()

    def test_explicit_resize_edits_only_selected_fields_and_never_starts(self):
        before = {"status": "Stopped", "cpus": 4, "memory": 8 * devctl.GIB, "disk": 30 * devctl.GIB}
        after = {**before, "memory": 12 * devctl.GIB, "disk": 90 * devctl.GIB}
        with patch.object(self.vm, "instance_info", side_effect=[before, after]), \
                patch.object(self.vm, "host_capacity", return_value=(10, 24 * devctl.GIB, None)), \
                patch.object(self.vm, "require_lima_version"), \
                patch.object(self.vm, "require_headroom") as space, patch.object(self.vm, "lima") as lima:
            self.vm.resize({"memory": 12, "disk": 90}, False)
        lima.assert_called_once_with("edit", "--tty=false", "--start=false", "--memory=12", "--disk=90", "agent")
        space.assert_called_once_with(60 * devctl.GIB)

    def test_resize_refuses_disk_shrink_and_host_oversubscription(self):
        instance = {"status": "Stopped", "cpus": 4, "memory": 8 * devctl.GIB, "disk": 90 * devctl.GIB}
        with patch.object(self.vm, "instance_info", return_value=instance), \
                patch.object(self.vm, "host_capacity", return_value=(10, 24 * devctl.GIB, None)), \
                patch.object(self.vm, "lima") as lima:
            for overrides, message in (({"disk": 80}, "shrink"), ({"memory": 24}, "RAM"), ({"cpus": 10}, "CPU")):
                with self.subTest(overrides=overrides), self.assertRaisesRegex(devctl.HostError, message):
                    self.vm.resize(overrides, False)
        lima.assert_not_called()

    def test_an_earlier_disk_image_is_reported_and_left_alone(self):
        self.vm.earlier_image.write_bytes(b"earlier guest")
        with contextlib.redirect_stdout(io.StringIO()) as printed, \
                patch.object(self.vm, "lima") as lima:
            self.vm.status()
        lima.assert_not_called()
        self.assertIn("agent: not created", printed.getvalue())
        self.assertIn(str(self.vm.earlier_image), printed.getvalue())
        self.assertEqual(self.vm.earlier_image.read_bytes(), b"earlier guest")

    def test_an_attached_earlier_image_blocks_a_second_guest(self):
        self.vm.earlier_image.write_bytes(b"earlier guest")
        with patch.object(devctl.os.path, "ismount", return_value=True), \
                patch.object(self.vm, "lima") as lima, contextlib.redirect_stdout(io.StringIO()) as printed:
            with self.assertRaisesRegex(devctl.HostError, "still attached"):
                self.vm.up()
            self.vm.status()
        lima.assert_not_called()
        self.assertIn("still attached", printed.getvalue())

    def test_commands_need_a_created_guest(self):
        for action in ("shell", "exec", "qualify", "archive"):
            with self.subTest(action=action), self.assertRaisesRegex(devctl.HostError, "not created"):
                self.vm.dispatch(action, [])

    def test_monitor_reconnect_selects_herdr_only_after_admission(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(self.vm, "herdr_targets", return_value=[]), \
                patch.object(self.vm, "dispatch", return_value=0) as dispatch, \
                patch.object(self.vm, "up") as up:
            self.assertEqual(self.vm.enter_shell(reconnect=True, choose_herdr=True), 0)
        dispatch.assert_called_once_with("reconnect", ["herdr"], admitted_uid="1001")
        up.assert_not_called()
        with patch.object(self.vm, "require_ready", side_effect=devctl.GuestNotRunning("stopped")), \
                patch.object(self.vm, "up") as up:
            with self.assertRaisesRegex(devctl.HostError, "stopped"):
                self.vm.enter_shell(reconnect=True, choose_herdr=True)
        up.assert_not_called()

    def test_regular_herdr_reconnect_skips_individual_agent_picker_and_never_starts(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "require_ready", return_value="1001") as ready, \
                patch.object(self.vm, "herdr_targets", side_effect=AssertionError("agent picker")), \
                patch.object(self.vm, "dispatch", return_value=0) as dispatch, \
                patch.object(self.vm, "up", side_effect=AssertionError("up")), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.vm.enter_shell(reconnect=True, herdr_browser=True), 0)
        ready.assert_called_once_with(allow_pending=True)
        dispatch.assert_called_once_with("reconnect", ["herdr"], admitted_uid="1001")
        self.assertIn("regular Linux Herdr", output.getvalue())
        self.assertTrue(devctl.parse_args(["reconnect", "--herdr-browser"]).herdr_browser)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            devctl.parse_args(["reconnect", "--herdr-browser", "--herdr"])
        for error in (devctl.GuestNotRunning("stopped"), devctl.HostError("security update pending")):
            with self.subTest(error=error), patch.object(self.vm, "require_ready", side_effect=error), \
                    patch.object(self.vm, "dispatch") as dispatch, patch.object(self.vm, "up") as up:
                with self.assertRaises(type(error)):
                    self.vm.enter_shell(reconnect=True, herdr_browser=True)
                dispatch.assert_not_called()
                up.assert_not_called()

    def test_direct_picker_reports_fallback_and_cancellation(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(self.vm, "herdr_targets", return_value=[]), \
                patch.object(self.vm, "dispatch", return_value=0), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(self.vm.enter_shell(reconnect=True, choose_herdr=True), 0)
        self.assertIn("No running agent terminal IDs", output.getvalue())
        row = dict(session="_review", terminal="term_ab", pane="w1:p1", provider="claude")
        with patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(self.vm, "herdr_targets", return_value=[row]), \
                patch("builtins.input", return_value=""), patch.object(self.vm, "dispatch") as dispatch, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.vm.enter_shell(reconnect=True, choose_herdr=True), 0)
        dispatch.assert_not_called()
        self.assertIn("cancelled", output.getvalue())

    def test_exact_terminal_reconnect_allows_compatible_pending_update(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "require_ready", return_value="1001") as ready, \
                patch.object(self.vm, "dispatch", return_value=0) as dispatch:
            self.assertEqual(self.vm.enter_shell(reconnect=True, terminal=("_review", "term_ab")), 0)
        ready.assert_called_once_with(allow_pending=True)
        dispatch.assert_called_once_with("reconnect", ["terminal", "_review", "term_ab"], admitted_uid="1001")
        self.assertEqual(devctl.parse_args(["reconnect", "--terminal=-dash:term_ab"]).terminal,
                         ("-dash", "term_ab"))

    def test_picker_uses_host_validated_direct_identity(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        row = dict(session="_review", terminal="term_ab", pane="w1:p1", provider="claude")
        with patch.object(self.vm, "require_ready", return_value="1001") as ready, \
                patch.object(self.vm, "herdr_targets", return_value=[row]), \
                patch("builtins.input", return_value="1"), \
                patch.object(self.vm, "dispatch", return_value=0) as dispatch:
            self.vm.enter_shell(reconnect=True, choose_herdr=True)
        ready.assert_called_once_with(allow_pending=True)
        dispatch.assert_called_once_with("reconnect", ["terminal", "_review", "term_ab"], admitted_uid="1001")

    @unittest.skipUnless(shutil.which("zsh") and shutil.which("jq"), "zsh and jq required")
    def test_herdr_picker_attaches_but_does_not_stop_or_open_unreachable_server(self):
        bin_dir = self.scratch / "herdr-fixture"
        bin_dir.mkdir()
        herdr = bin_dir / "herdr"
        herdr.write_text(
            '#!/bin/sh\nif [ "$1" = session ]; then printf "%s\\n" "$FIXTURE"; '
            'else printf "herdr %s\\n" "$*"; fi\n')
        herdr.chmod(0o700)
        picker = bin_dir / "fzf"
        picker.write_text(
            '#!/bin/sh\nfor arg in "$@"; do case "$arg" in *"session stop"*) exit 99;; esac; done\n'
            "head -n 1\n")
        picker.chmod(0o700)
        source = ROOT / "stow/zsh/.config/zsh/functions.zsh"
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
        args = ["zsh", "-f", "-c", 'source "$1"; hr', "fixture", source]
        env["FIXTURE"] = '{"sessions":[{"name":"live","running":true},{"name":"stopped","running":false}]}'
        result = subprocess.run(args, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "herdr --session=live client")
        env["HERDR_SESSION"] = "inherited"
        env["FIXTURE"] = '{"sessions":[{"name":"default","running":true,"default":true}]}'
        result = subprocess.run(args, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "herdr --session=default client")
        env["FIXTURE"] = '{"sessions":[{"name":"lost","running":false,"connection_error":"offline"}]}'
        result = subprocess.run(args, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unreachable", result.stderr)
        self.assertFalse(result.stdout)
        for fixture in ('{"sessions":[]}', '{"sessions":[{"name":"sleeping","running":false}]}'):
            env["FIXTURE"] = fixture
            result = subprocess.run(args, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertFalse(result.stdout)


    def test_dotfile_stow_accepts_the_links_made_by_host_config(self):
        if not shutil.which("stow"):
            self.skipTest("GNU stow is not installed")
        home = Path(tempfile.mkdtemp(dir=self.scratch)).resolve()
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        subprocess.run(["bash", ROOT / "scripts/host_config.sh"], check=True,
                       env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, capture_output=True)
        subprocess.run(["stow", f"--dir={ROOT / 'stow'}", f"--target={home}", "--simulate",
                        "--restow", "cmux", "ghostty", "herdr"], check=True, env=env, capture_output=True)

    def test_terminal_settings_do_not_let_guest_output_touch_the_clipboard_silently(self):
        settings = (ROOT / "stow/ghostty/.config/ghostty/config").read_text()
        self.assertIn("clipboard-read = deny", settings)
        self.assertIn("clipboard-write = ask", settings)

    def test_lima_receives_an_allowlisted_environment(self):
        hostile = {
            "LIMA_HOME": "/outside", "LIMA_INSTANCE": "different",
            "LIMA_TEMPLATES_PATH": "/outside", "SSH": "/outside/ssh",
            "SSH_AUTH_SOCK": "/outside/socket", "TMPDIR": "/outside",
            "https_proxy": "secret", "XDG_CACHE_HOME": "/outside",
            "GH_TOKEN": "secret", "VZ_USE_TRAVELLING_DISK": "true",
        }
        with patch.dict(os.environ, hostile):
            env = self.vm.lima_environment()
        self.assertEqual(env["LIMA_HOME"], str(self.vm.lima_home))
        self.assertEqual(env["HOME"], str(self.vm.root / "home"))
        self.assertTrue(env["SSH"].startswith("/usr/bin/ssh "))
        self.assertEqual(set(env), {"HOME", "LIMA_HOME", "PATH", "SSH", "LC_ALL"})
        self.assertFalse(set(env.values()) & {"secret", "/outside", "different"})

    def test_storage_status_parses_bytes_and_never_prints_guest_text(self):
        completed = subprocess.CompletedProcess(
            ["limactl"], 0, b"10737418240 2147483648 8589934592\n1073741824\n536870912\n", b"",
        )
        output = io.StringIO()
        with patch.object(self.vm, "lima", return_value=completed) as lima, contextlib.redirect_stdout(output):
            self.vm.storage_status("1001")
        self.assertIn("Guest filesystem: 2.0 GiB used, 8.0 GiB available of 10.0 GiB", output.getvalue())
        self.assertIn("Workspace checkouts: 1.0 GiB", output.getvalue())
        self.assertIn("Disposable task caches: 512 MiB", output.getvalue())
        args = lima.call_args.args
        self.assertIn("/usr/bin/python3", args)
        self.assertTrue(lima.call_args.kwargs["capture_stderr"])

    def test_storage_status_rejects_non_numeric_guest_output(self):
        completed = subprocess.CompletedProcess(["limactl"], 0, b"guest-controlled text\n", b"")
        with patch.object(self.vm, "lima", return_value=completed):
            with self.assertRaisesRegex(devctl.HostError, "malformed"):
                self.vm.storage_status("1001")

    def test_compatible_changes_reconnect_but_security_changes_cannot(self):
        assets = self.vm.provision_assets()
        stamp = self.vm.root / "provision.sha256"
        original = self.vm.provision_digest(assets) + " " + self.vm.security_digest(assets)
        devctl.record(stamp, original)
        with patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "ready_in_guest", return_value="1001") as admitted, \
                patch.object(self.vm, "provision_assets", return_value=assets), \
                contextlib.redirect_stderr(io.StringIO()) as diagnostics:
            assets["workspace.py"] += b"\n# compatible"
            self.assertEqual(self.vm.require_ready(allow_pending=True), "1001")
            self.assertIn("Compatible guest update pending", diagnostics.getvalue())
            admitted.assert_called_once()
            assets["provision.sh"] += b"\n# critical"
            with self.assertRaisesRegex(devctl.HostError, "security or infrastructure"):
                self.vm.require_ready(allow_pending=True)
            admitted.assert_called_once()
            self.assertEqual(stamp.read_text().strip(), original)

    def test_recovery_is_fixed_admin_operation_not_agent_admission(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        stamp = self.vm.root / "provision.sha256"
        devctl.record(stamp, "pending")
        token = "123:00000000-1111-2222-3333-444444444444:765"
        rows = [{"pid": 123, "ppid": 1, "name": "herdr\x1b[31m", "seconds": 30, "token": token},
                {"pid": 456, "ppid": 123, "name": "rootless", "seconds": 1, "token": None}]
        responses = [subprocess.CompletedProcess([], 0, json.dumps(rows).encode(), b""),
                     subprocess.CompletedProcess([], 0, b"SIGTERM sent\n", b"")]
        with self.vm.lock("shell"), self.vm.lock("recover"), \
                patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "require_ready", side_effect=AssertionError("admission")), \
                patch.object(self.vm, "prepare_credentials", side_effect=AssertionError("credentials")), \
                patch.object(self.vm, "up", side_effect=AssertionError("up")), \
                patch.object(self.vm, "lima", side_effect=responses) as lima, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.vm.dispatch("recover", []), 0)
            self.assertEqual(self.vm.dispatch("recover", [token]), 0)
        self.assertIn(token, output.getvalue())
        self.assertIn("inspect only", output.getvalue())
        self.assertNotIn("\x1b", output.getvalue())
        for call, args in zip(lima.call_args_list, [[], [token]]):
            self.assertEqual(call.args, tuple(self.vm.admin_args(
                "/usr/bin/sudo", "-n", "/usr/bin/python3", "-I", "-c", devctl.RECOVERY_PROBE, *args)))
            self.assertTrue(call.kwargs["capture_stderr"])
        self.assertEqual(stamp.read_text().strip(), "pending")

    def test_recovery_refuses_stopped_guest_and_invalid_target(self):
        with patch.object(self.vm, "state", return_value="Stopped"), \
                patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "running guest"):
                self.vm.recover([])
            lima.assert_not_called()
        with patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "Invalid recovery target"):
                self.vm.recover(["123; ls"])
            lima.assert_not_called()

    def test_recovery_cli_requires_exact_target_and_explicit_confirmation(self):
        token = "123:00000000-1111-2222-3333-444444444444:765"
        self.assertEqual(devctl.parse_args(["recover"]).args, [])
        self.assertEqual(devctl.parse_args(["recover", "--terminate", token, "--confirm"]).args, [token])
        self.assertEqual(devctl.parse_args(["recover", "--all", "--confirm"]).args, ["--all"])
        for args in (["--terminate", token], ["--confirm"], ["--terminate", "123", "--confirm"],
                     ["--all"], ["--all", "--terminate", token, "--confirm"]):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                devctl.parse_args(["recover", *args])

    def test_bulk_recovery_signals_snapshotted_children_before_parents(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        stamp = self.vm.root / "provision.sha256"
        devctl.record(stamp, "pending")
        def row(pid, ppid, token=True):
            return {"pid": pid, "ppid": ppid, "name": "work", "seconds": 1,
                    "token": f"{pid}:00000000-1111-2222-3333-444444444444:765" if token else None}
        # The child PID is lower than its parent, so numeric sorting would be wrong.
        rows = [row(100, 300), row(200, 1, False), row(300, 1), row(400, 100)]
        with self.vm.lock("shell"), self.vm.lock("recover"), \
                patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "require_ready", side_effect=AssertionError("admission")), \
                patch.object(self.vm, "up", side_effect=AssertionError("up")), \
                patch.object(self.vm, "prepare_credentials", side_effect=AssertionError("credentials")), \
                patch.object(self.vm, "recovery_rows", side_effect=[rows, []]), \
                patch.object(self.vm, "terminate_recovery_target") as term, \
                patch.object(self.vm, "require_guest_idle") as idle, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.vm.dispatch("recover", ["--all"]), 0)
        self.assertEqual([call.args[0] for call in term.call_args_list],
                         [rows[3]["token"], rows[0]["token"], rows[2]["token"]])
        idle.assert_called_once_with()
        self.assertIn("No blocking guest workloads", out.getvalue())
        self.assertEqual(stamp.read_text().strip(), "pending")

    def test_bulk_recovery_does_not_chase_new_or_unsignalable_processes(self):
        target = {"pid": 100, "ppid": 1, "name": "work", "seconds": 1,
                  "token": "100:00000000-1111-2222-3333-444444444444:765"}
        new = dict(target, pid=101, token="101:00000000-1111-2222-3333-444444444444:766")
        inspect = dict(target, pid=102, token=None)
        with patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "recovery_rows", side_effect=[[target, inspect]] + [[new, inspect]] * 6), \
                patch.object(self.vm, "terminate_recovery_target", side_effect=devctl.HostError("gone")) as term, \
                patch.object(devctl.time, "sleep"), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(devctl.HostError, "Recovery incomplete"):
                self.vm.recover(["--all"])
        term.assert_called_once_with(target["token"])
        self.assertIn(new["token"], out.getvalue())
        self.assertIn("inspect only", out.getvalue())

    def test_bulk_recovery_refuses_cyclic_snapshot_before_signaling(self):
        rows = [{"pid": 100, "ppid": 101, "token": "target-a"},
                {"pid": 101, "ppid": 100, "token": "target-b"}]
        with patch.object(self.vm, "terminate_recovery_target") as term:
            with self.assertRaisesRegex(devctl.HostError, "process tree"):
                self.vm.recover_all(rows)
        term.assert_not_called()

    def test_recovery_cannot_race_host_lifecycle_mutation(self):
        with self.vm.lock("up"), self.assertRaisesRegex(devctl.HostError, "active"):
            with self.vm.lock("recover"):
                pass

    def test_compatible_refresh_does_not_execute_full_provisioning(self):
        assets = self.vm.provision_assets()
        stamp = self.vm.root / "provision.sha256"
        devctl.record(stamp, self.vm.provision_digest(assets) + " " + self.vm.security_digest(assets))
        assets["workspace.py"] += b"\n# compatible"
        with patch.object(self.vm, "provision_assets", return_value=assets), \
                patch.object(self.vm, "ready_in_guest", return_value="1001"), \
                patch.object(self.vm, "require_guest_idle"), patch.object(self.vm, "lima") as lima:
            self.vm.provision()
        script = lima.call_args.kwargs["input_bytes"]
        self.assertIn(b"flock -nx 7", script)
        self.assertIn(b"/usr/local/bin/guest-workspace", script)
        self.assertNotIn(b'provision.sh"', script)
        self.assertEqual(stamp.read_text().strip().split()[0], self.vm.provision_digest(assets))

    def test_workload_racing_the_first_probe_preserves_old_stamp(self):
        stamp = self.vm.root / "provision.sha256"
        devctl.record(stamp, "old")
        refusal = subprocess.CalledProcessError(75, ["limactl", "shell"])
        with patch.object(self.vm, "require_guest_idle"), patch.object(self.vm, "lima", side_effect=refusal):
            with self.assertRaisesRegex(devctl.HostError, "no changes applied"):
                self.vm.provision()
        self.assertEqual(stamp.read_text().strip(), "old")

    def test_cli_help_has_workflow_and_subcommand_description(self):
        for args, expected in ((["help"], "Typical workflow:"), (["help", "reconnect"], "never")):
            with self.subTest(args=args), contextlib.redirect_stdout(io.StringIO()) as output:
                with self.assertRaises(SystemExit) as exit_code:
                    devctl.parse_args(args)
                self.assertEqual(exit_code.exception.code, 0)
                if args[-1] == "reconnect":
                    expected = "without updating"
                self.assertIn(expected, output.getvalue())

    def test_busy_guest_keeps_existing_stamp_and_refuses_provision(self):
        stamp = self.vm.root / "provision.sha256"
        stamp.write_text("previous")
        stamp.chmod(0o600)
        with patch.object(self.vm, "provision_assets", return_value={"provision.sh": b"new"}), \
                patch.object(self.vm, "require_guest_idle", side_effect=devctl.HostError("busy")), \
                patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "busy"):
                self.vm.provision()
            lima.assert_not_called()
        self.assertEqual(stamp.read_text(), "previous")

    def test_busy_guest_refuses_ordinary_stop(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        with patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "require_guest_idle", side_effect=devctl.HostError("busy")), \
                patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "busy"):
                self.vm.stop()
            lima.assert_not_called()

    def test_failed_provision_cannot_admit_agent(self):
        with patch.object(self.vm, "state", return_value="Running"):
            with self.assertRaisesRegex(devctl.HostError, "provision"):
                self.vm.require_ready()

    def test_provision_does_not_publish_before_guest_health_succeeds(self):
        assets = {"nftables.conf": b"rules", "provision.sh": b"exit 0", "workspace.py": b""}
        with patch.object(self.vm, "provision_assets", return_value=assets), \
                patch.object(self.vm, "require_guest_idle"), \
                patch.object(self.vm, "lima"), \
                patch.object(self.vm, "ready_in_guest", side_effect=devctl.HostError("late failure")):
            with self.assertRaisesRegex(devctl.HostError, "late failure"):
                self.vm.provision()
        self.assertFalse((self.vm.root / "provision.sha256").exists())

    def test_provision_timeout_leaves_no_admission_stamp_and_uses_guest_log(self):
        stamp = self.vm.root / "provision.sha256"
        stamp.write_text("previous provision")
        stamp.chmod(0o600)
        failure = subprocess.TimeoutExpired(["limactl", "shell"], 900)
        assets = {"nftables.conf": b"rules", "provision.sh": b"exit 0", "workspace.py": b""}
        with patch.object(self.vm, "provision_assets", return_value=assets), \
                patch.object(self.vm, "require_guest_idle"), \
                patch.object(self.vm, "report_provision_failure"), \
                patch.object(self.vm, "lima", side_effect=failure) as lima:
            with self.assertRaisesRegex(devctl.HostError, "timed out"):
                self.vm.provision()
        options = lima.call_args.kwargs
        self.assertLessEqual(options["timeout"], 900)
        self.assertIn(b'install -d -m 0700 /var/log/devbox', options["input_bytes"])
        self.assertIn(b'</dev/null >/var/log/devbox/provision.log 2>&1', options["input_bytes"])
        self.assertFalse(stamp.exists())

    def test_admission_compares_shipped_installed_and_effective_firewall(self):
        self.assertIn('sha256sum /etc/nftables.conf', devctl.ADMISSION_CHECK)
        self.assertIn('nft -s list table inet devbox', devctl.ADMISSION_CHECK)
        self.assertIn('cmp -s /var/lib/devbox/firewall.nft', devctl.ADMISSION_CHECK)
        failure = subprocess.CalledProcessError(1, ["limactl", "shell"])
        with patch.object(self.vm, "lima", side_effect=failure) as lima:
            with self.assertRaisesRegex(devctl.HostError, "firewall"):
                self.vm.ready_in_guest()
        self.assertTrue(lima.call_args.kwargs["capture_stderr"])
        self.assertEqual(lima.call_args.args[-3], devctl.ADMISSION_CHECK)
        self.assertEqual(lima.call_args.args[-1], devctl.digest(devctl.ASSETS["nftables.conf"].read_bytes()))

    def test_firewall_and_sudo_policy_control_admission(self):
        data = self.scratch / "guest"
        data.mkdir()
        tools = data / "bin"
        tools.mkdir()
        installed = data / "nftables.conf"
        installed.write_text("checked config")
        (data / "ready").write_text("codex-cli test\n")
        expected_policy = "table inet devbox { policy drop; }\n"
        (data / "firewall.nft").write_text(expected_policy)
        effective = data / "effective"
        helpers = {
            "stat": '''case "$2" in "%u:%g") echo 0:0;; "%a") echo 644;; esac''',
            "sha256sum": 'shasum -a 256 "$@"',
            "systemctl": "exit 0",
            "nft": 'cat "$DEVCTL_TEST_EFFECTIVE"',
            "id": 'case "$1" in -u) echo 1001;; -Gn) echo agent;; esac',
            "passwd": 'echo "agent L"',
            "sudo": (
                'case "$*" in '
                '"-n -l -U devadmin") exit 0;; '
                '"-n -l -U agent") echo "$DEVCTL_TEST_SUDO_LIST"; exit 0;; '
                '"-n -u agent -- /usr/bin/id -u") echo 1001;; '
                '"-n -u agent -- /usr/bin/sudo -n -- /usr/bin/true") '
                'test "$DEVCTL_TEST_AGENT_CAN_SUDO" = yes;; '
                '*) exit 77;; esac'
            ),
            "hostname": 'echo lima-agent',
            # Socket-activated sshd leaves no runtime directory once the service stops.
            "sshd": f'test -d "{data}/run-sshd" || exit 255; echo "denyusers agent"',
        }
        for name, script in helpers.items():
            helper = tools / name
            helper.write_text(f"#!/bin/sh\n{script}\n")
            helper.chmod(0o700)
        shell_check = (devctl.ADMISSION_CHECK
                       .replace("/var/lib/devbox", str(data))
                       .replace("/run/sshd", str(data / "run-sshd"))
                       .replace("/etc/nftables.conf", str(installed))
                       .replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C", ""))
        env = {"DEVCTL_TEST_EFFECTIVE": str(effective), "PATH": f"{tools}:/usr/bin:/bin"}
        args = ["/bin/bash", "-c", shell_check, "admission", devctl.digest(installed.read_bytes())]
        denial = "User agent is not allowed to run sudo on lima-agent."
        cases = [
            (expected_policy, denial, "no", True),
            ("", denial, "no", False),
            ("table inet devbox { policy accept; }\n", denial, "no", False),
            (expected_policy, "User agent may run the following commands", "no", False),
            (expected_policy, "sudo: unable to query policy", "no", False),
            (expected_policy, denial, "yes", False),
        ]
        for observed, sudo_list, can_sudo, admitted in cases:
            with self.subTest(observed=observed, sudo_list=sudo_list, can_sudo=can_sudo):
                effective.write_text(observed)
                result = subprocess.run(args, capture_output=True, check=False, env={
                    **env, "DEVCTL_TEST_SUDO_LIST": sudo_list, "DEVCTL_TEST_AGENT_CAN_SUDO": can_sudo,
                })
                if admitted:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, b"1001\n")
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, b"")

    def test_guest_command_uses_an_owner_only_creation_mask(self):
        args = self.vm.agent_args(["/bin/bash", "-c", "umask"], "1001")
        command_index = args.index("-c") + 1
        shell_check = args[command_index].replace("/home/agent", '"$DEVCTL_TEST_HOME"')
        env = {**os.environ, "DEVCTL_TEST_HOME": str(self.scratch)}
        result = subprocess.run(["/bin/bash", "-c", 'umask 002; exec "$@"', "fixture",
                                 "/bin/bash", "-c", shell_check, *args[command_index + 1:]],
                                check=True, capture_output=True, text=True, env=env)
        self.assertEqual(int(result.stdout.strip(), 8), 0o077)

    def test_default_make_entry_points_select_minimal_bootstrap(self):
        for target in ("bootstrap", "host", "brew", "sync"):
            with self.subTest(target=target):
                result = subprocess.run(["make", "-n", target], cwd=ROOT, check=True,
                                        capture_output=True, text=True)
                self.assertEqual(result.stdout.strip(), "/bin/bash -p scripts/bootstrap.sh")
        manifest = (ROOT / "brew/Brewfile.host").read_text().splitlines()
        self.assertEqual([line for line in manifest if line.startswith(('brew ', 'cask '))],
                         ['brew "herdr"', 'cask "cmux"'])
        self.assertNotIn("lock-my-keyboard", "\\n".join(manifest))
        self.assertIn('cask "mahboobmonnamd/lock-my-keyboard/lock-my-keyboard"',
                      (ROOT / "brew/Brewfile.personal").read_text())
        # Lima is separate so a Mac that may not run VMs still gets a working host.
        vm = (ROOT / "brew/Brewfile.vm").read_text().splitlines()
        self.assertEqual([line for line in vm if line and not line.startswith("#")], ['brew "lima"'])
        self.assertNotIn("Brewfile.vm", (ROOT / "scripts/bootstrap.sh").read_text())
        plan = subprocess.run(["make", "-n", "vm"], cwd=ROOT, check=True,
                              capture_output=True, text=True).stdout
        self.assertEqual(plan.strip(), "brew bundle --file=brew/Brewfile.vm")

    def test_maintained_manifests_carry_no_host_coding_agents(self):
        banned = {"antigravity", "antigravity-cli", "claude", "claude-code", "codex", "cursor",
                  "opencode", "opencode-desktop", "openclaw", "warp", "terax", "chatgpt",
                  "ollama-app", "grok-build-app"}
        manifests = sorted((ROOT / "brew").glob("Brewfile.*"))
        self.assertEqual([path.name for path in manifests if path.name != "Brewfile.local"],
                         ["Brewfile.dev", "Brewfile.host", "Brewfile.local.example",
                          "Brewfile.personal", "Brewfile.shell", "Brewfile.vm", "Brewfile.work"])
        for path in manifests:
            if path.name == "Brewfile.local":
                continue
            names = set(re.findall(r'^(?:brew|cask) "([^"]+)"', path.read_text(), re.M))
            self.assertFalse(names & banned, path.name)

    def test_work_machine_manifests_exclude_software_not_free_or_not_allowed_there(self):
        def active(name):
            text = (ROOT / "brew" / name).read_text()
            return set(re.findall(r'^((?:brew|cask) "[^"]+")', text, re.M))

        work = set().union(*(active(f"Brewfile.{name}") for name in ("host", "shell", "dev", "vm", "work")))
        # The Docker CLI formula is Apache-2.0; the Docker Desktop app is not free for every employer.
        self.assertFalse(work & {'cask "orbstack"', 'cask "docker"', 'cask "docker-desktop"',
                                 'cask "tailscale-app"', 'cask "discord"', 'cask "google-drive"',
                                 'cask "brave-browser"'})
        # Explicit work-profile decision: employer-approved Terraform, not OpenTofu.
        self.assertIn('brew "hashicorp/tap/terraform"', active("Brewfile.work"))
        self.assertNotIn('brew "opentofu"', work)
        # Colima runs a VM, so a company laptop gets an engine only after IT approves one.
        # Each Mac has one Docker engine: no second engine or bundled CLI is installed beside it.
        self.assertFalse(work & {'brew "colima"', 'brew "podman"', 'brew "docker"'})
        for line in ("colima", "docker", "docker-compose", "docker-buildx"):
            self.assertRegex((ROOT / "brew/Brewfile.work").read_text(), rf'(?m)^# brew "{line}"$')
        personal = set().union(*(active(f"Brewfile.{name}") for name in ("host", "shell", "dev", "vm", "personal")))
        self.assertIn('cask "orbstack"', personal)
        self.assertFalse(personal & {'brew "colima"', 'brew "podman"', 'brew "docker"',
                                     'brew "docker-compose"', 'brew "docker-buildx"'})
        for profile in ("work", "personal"):
            plan = subprocess.run(["make", "-n", profile], cwd=ROOT, check=True,
                                  capture_output=True, text=True).stdout
            self.assertIn(f"brew/Brewfile.{profile}", plan)
            other = "personal" if profile == "work" else "work"
            self.assertNotIn(f"brew/Brewfile.{other}", plan)

    def test_dev_tools_used_by_the_dotfiles_are_restored(self):
        dev = (ROOT / "brew/Brewfile.dev").read_text()
        aliases = (ROOT / "stow/zsh/.config/zsh/aliases.zsh").read_text()
        for tool in ("kubecolor", "lazydocker"):
            self.assertIn(tool, aliases)
            self.assertRegex(dev, rf'(?m)^brew "{tool}"')
        for tool in ("kubernetes-cli", "helm", "k9s", "kind", "mise", "shellcheck"):
            self.assertRegex(dev, rf'(?m)^brew "{tool}"')
        self.assertEqual(re.findall(r'(?m)^cask "([^"]+)"', dev), ["visual-studio-code"])
        for profile in ("personal", "work"):
            self.assertNotRegex((ROOT / "brew" / f"Brewfile.{profile}").read_text(),
                                r'(?m)^cask "visual-studio-code"')

    def test_drift_check_needs_to_know_which_machine_it_is_on(self):
        result = subprocess.run(["bash", ROOT / "scripts/brew_check.sh"], capture_output=True,
                                text=True, env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("PROFILE=work", result.stderr)

    def test_host_config_links_settings_and_keeps_existing_files(self):
        home = Path(tempfile.mkdtemp(dir=self.scratch))
        existing = home / ".config/herdr/config.toml"
        existing.parent.mkdir(parents=True)
        existing.write_text("previous")
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
        for _ in range(2):
            subprocess.run(["bash", ROOT / "scripts/host_config.sh"], check=True, env=env,
                           capture_output=True)
        self.assertTrue(existing.samefile(ROOT / "stow/herdr/.config/herdr/config.toml"))
        backups = list(existing.parent.glob("config.toml.pre-setup.*.bak"))
        self.assertEqual([backup.read_text() for backup in backups], ["previous"])
        self.assertTrue((home / ".config/cmux/cmux.json").is_symlink())

    def test_host_config_retires_only_dead_links_of_the_removed_herdr_plugin(self):
        gone = ROOT / "stow/herdr/.config/herdr/plugins"
        for relative in (".config/herdr/plugins", ".config/herdr/plugins/pane-numbers"):
            home = Path(tempfile.mkdtemp(dir=self.scratch))
            link = home / relative
            link.parent.mkdir(parents=True)
            link.symlink_to(os.path.relpath(gone if link.name == "plugins" else gone / "pane-numbers",
                                            link.parent.resolve()))
            own = home / ".config/herdr/mine"
            own.parent.mkdir(parents=True, exist_ok=True)
            own.symlink_to(home / "elsewhere")
            subprocess.run(["bash", ROOT / "scripts/host_config.sh"], check=True,
                           env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, capture_output=True)
            self.assertFalse(link.is_symlink(), relative)
            self.assertTrue(own.is_symlink())

    def test_shared_herdr_settings_need_no_plugin(self):
        # The same file is copied into the guest, which has no plugins installed.
        settings = (ROOT / "stow/herdr/.config/herdr/config.toml").read_text()
        self.assertNotIn("plugin_action", settings)
        self.assertIn("resume_agents_on_restore = false", settings)

    def test_host_config_reports_settings_that_would_reopen_the_clipboard(self):
        for relative in (".config/ghostty/config.ghostty",
                         "Library/Application Support/com.mitchellh.ghostty/config"):
            home = Path(tempfile.mkdtemp(dir=self.scratch))
            override = home / relative
            override.parent.mkdir(parents=True)
            env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
            for setting, status in (("clipboard-read = allow", 1), ("  clipboard-write=allow", 1),
                                    ("clipboard-read = ask", 1), ('clipboard-read = "ask"', 1),
                                    ("clipboard-write = ask", 0), ('clipboard-write = "deny"', 0),
                                    ('clipboard-read = "deny"\n# clipboard-read = allow', 0)):
                override.write_text(setting + "\n")
                result = subprocess.run(["bash", ROOT / "scripts/host_config.sh"], env=env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, status, setting + result.stderr)
                self.assertEqual(override.read_text(), setting + "\n")
                if status:
                    self.assertIn(str(override), result.stderr)

    def test_clipboard_image_uses_binary_guest_input_and_validated_path(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        data = devctl.PNG_HEADER + b"fixture"
        path = b"/tmp/devbox-images-1001/image-" + b"a" * 32 + b".png"
        with self.vm.lock("shell"), self.vm.lock("paste-image"), \
                patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(devctl, "clipboard_png", return_value=data), \
                patch.object(self.vm, "lima", return_value=subprocess.CompletedProcess([], 0, path + b"\n")) as lima, \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(self.vm.dispatch("paste-image", []), 0)
            self.assertEqual(lima.call_args.kwargs["input_bytes"], data)
            self.assertEqual(printed.getvalue().strip(), path.decode())
            lima.return_value.stdout = b"/etc/passwd"
            with self.assertRaisesRegex(devctl.HostError, "invalid image path"):
                self.vm.dispatch("paste-image", [])

    def test_relay_stdin_png_uses_normal_admission_and_never_reads_host_clipboard(self):
        from unittest.mock import Mock
        self.vm.instance_dir.mkdir(mode=0o700)
        data = devctl.PNG_HEADER + b"fixture"
        path = b"/tmp/devbox-images-1001/image-" + b"a" * 32 + b".png"
        stdin = Mock(buffer=io.BytesIO(data))
        with patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "require_ready", return_value="1001") as ready, \
                patch.object(devctl.sys, "stdin", stdin), \
                patch.object(devctl, "clipboard_png", side_effect=AssertionError("clipboard read")), \
                patch.object(self.vm, "lima", return_value=subprocess.CompletedProcess([], 0, path)) as lima, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.vm.dispatch("paste-image", ["stdin-png"]), 0)
            ready.assert_called_once_with(allow_pending=True)
            self.assertEqual(lima.call_args.kwargs["input_bytes"], data)
            self.assertEqual(output.getvalue().strip(), path.decode())
            lima.reset_mock()
            stdin.buffer = io.BytesIO(b"not PNG")
            with self.assertRaisesRegex(devctl.HostError, "Expected a PNG"):
                self.vm.dispatch("paste-image", ["stdin-png"])
            lima.assert_not_called()
            ready.side_effect = devctl.HostError("security update pending")
            stdin.buffer = io.BytesIO(data)
            with self.assertRaisesRegex(devctl.HostError, "security update"):
                self.vm.dispatch("paste-image", ["stdin-png"])
            self.assertEqual(stdin.buffer.tell(), 0)
            lima.assert_not_called()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            devctl.parse_args(["paste-image", "--stdin-png", "--cmux"])

    def test_seyal_pane_skips_cmux_relay(self):
        from unittest.mock import Mock
        clipboard = Mock()
        env = {"SEYAL_PANE": "p1", "CMUX_SURFACE_ID": "12345678-1234-1234-1234-123456789abc"}
        with patch.dict(os.environ, env), \
                patch.object(devctl, "host_helper", return_value=clipboard), \
                patch.object(self.vm, "run_agent", return_value=7) as run:
            self.assertEqual(self.vm.run_cmux_agent(["zsh"], "1001", direct=False), 7)
            run.assert_called_once_with(["zsh"], "1001", interactive=True)
            clipboard.foreground_connection.assert_not_called()

    def test_direct_cmux_relay_requires_verified_connection(self):
        from unittest.mock import Mock
        clipboard, relay = Mock(), Mock()
        with patch.object(devctl, "host_helper", side_effect=lambda name: clipboard if name == "cmux_clipboard" else relay), \
                patch.object(self.vm, "run_agent", return_value=7) as run:
            clipboard.direct_connection.return_value = contextlib.nullcontext(None)
            self.assertEqual(self.vm.run_cmux_agent(["codex"], "1001"), 7)
            run.assert_called_once_with(["codex"], "1001", interactive=True)
            relay.run_pty.assert_not_called()
            run.reset_mock()
            clipboard.direct_connection.return_value = contextlib.nullcontext({"pid": 1})
            relay.darwin_temp_root.return_value = self.scratch
            relay.run_pty.return_value = 8
            self.assertEqual(self.vm.run_cmux_agent(["codex"], "1001"), 8)
            run.assert_not_called()
            self.assertEqual(relay.run_pty.call_args.args[0][0], devctl.LIMACTL)

    def test_ordinary_cmux_shell_and_herdr_use_in_band_relay_without_direct_marker(self):
        from unittest.mock import Mock
        self.vm.instance_dir.mkdir(mode=0o700)
        clipboard, relay = Mock(), Mock()
        surface = "12345678-1234-1234-1234-123456789abc"
        clipboard.foreground_connection.return_value = {"pid": 1}
        relay.darwin_temp_root.return_value = self.scratch
        relay.run_pty.return_value = 7
        with patch.dict(os.environ, {"CMUX_SURFACE_ID": surface}), \
                patch.object(devctl, "host_helper", side_effect=lambda name: clipboard if name == "cmux_clipboard" else relay), \
                patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(self.vm, "sync_clock"), patch.object(self.vm, "prepare_credentials"), \
                patch.object(self.vm, "run_agent") as plain:
            for action, args in (("shell", []), ("reconnect", []), ("reconnect", ["herdr"])):
                with self.subTest(action=action, args=args):
                    self.assertEqual(self.vm.dispatch(action, args), 7)
            self.assertEqual(relay.run_pty.call_count, 3)
            clipboard.direct_connection.assert_not_called()
            plain.assert_not_called()
            clipboard.foreground_connection.return_value = None
            plain.return_value = 8
            self.assertEqual(self.vm.dispatch("shell", []), 8)
            plain.assert_called_once()
            self.assertEqual(relay.run_pty.call_count, 3)
            clipboard.direct_connection.assert_not_called()

    def test_linux_palette_uses_visible_commands_and_regular_herdr_option(self):
        text = (ROOT / "stow/cmux/.config/cmux/cmux.json").read_text()
        config = json.loads("\n".join(line for line in text.splitlines()
                                        if not line.lstrip().startswith("//")))
        actions = config["actions"]
        browser = actions["linux-herdr-browser"]
        self.assertEqual(browser["title"], "Open Linux Herdr (existing session)")
        self.assertTrue(browser["command"].endswith("reconnect --herdr-browser"))
        for key in ("reconnect-linux", "linux-herdr-browser", "linux-agent-terminal"):
            self.assertEqual(actions[key]["target"], "newTabInCurrentPane")
            self.assertFalse(actions[key]["command"].startswith("exec "))

    def test_palette_uses_legacy_checkout_only_if_its_config_is_linked(self):
        path = "stow/cmux/.config/cmux/cmux.json"
        text = (ROOT / path).read_text()
        config = json.loads("\n".join(line for line in text.splitlines()
                                      if not line.lstrip().startswith("//")))
        command = config["actions"]["reconnect-linux"]["command"]
        with tempfile.TemporaryDirectory() as home:
            home = Path(home).resolve()
            fresh = home / "system-setup"
            legacy = home / "Developer/system-setup"
            for checkout, label in ((fresh, "fresh"), (legacy, "legacy")):
                script = checkout / "scripts/devctl"
                script.parent.mkdir(parents=True)
                script.write_text(f'#!/bin/sh\nprintf "%s %s\\n" {label} "$1"\n')
                script.chmod(0o700)
            for checkout in (fresh, legacy):
                target = checkout / path
                target.parent.mkdir(parents=True)
                target.touch()
            link = home / ".config/cmux/cmux.json"
            link.parent.mkdir(parents=True)
            env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
            result = subprocess.check_output(["/bin/sh", "-c", command], env=env)
            self.assertEqual(result, b"fresh reconnect\n")
            link.symlink_to(legacy / path)
            result = subprocess.check_output(["/bin/sh", "-c", command], env=env)
            self.assertEqual(result, b"legacy reconnect\n")
            # An untrusted file in the share can point back to the active config.
            link.unlink()
            link.symlink_to(fresh / path)
            (legacy / path).unlink()
            (legacy / path).symlink_to(fresh / path)
            result = subprocess.check_output(["/bin/sh", "-c", command], env=env)
            self.assertEqual(result, b"fresh reconnect\n")

    @unittest.skipIf(os.geteuid() == 0, "devctl refuses to run as root")
    def test_cmux_target_captured_before_lifecycle_admission(self):
        from unittest.mock import Mock
        helper = Mock()
        events = []
        helper.capture.side_effect = lambda root: events.append("capture") or ("original", "token")
        def dispatch(*args, **kwargs):
            events.append("dispatch")
            self.assertEqual(kwargs["clipboard_target"], ("original", "token"))
            return 0
        with patch.object(devctl.platform, "system", return_value="Darwin"), \
                patch.object(devctl.platform, "machine", return_value="arm64"), \
                patch.object(devctl, "ManagedVM", return_value=self.vm), \
                patch.object(devctl, "host_helper", return_value=helper), \
                patch.object(self.vm, "dispatch", side_effect=dispatch):
            self.assertEqual(devctl.main(["paste-image", "--cmux"]), 0)
        self.assertEqual(events, ["capture", "dispatch"])

    def test_cmux_clipboard_captures_before_transfer_and_validates_before_delivery(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        path = b"/tmp/devbox-images-1001/image-" + b"a" * 32 + b".png"
        from unittest.mock import Mock
        helper = Mock()
        events = []
        helper.capture.side_effect = lambda root: events.append("capture") or ("surface", "generation")
        helper.deliver.side_effect = lambda *args: events.append("deliver")
        with patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(devctl, "host_helper", return_value=helper), \
                patch.object(devctl, "clipboard_png", side_effect=lambda: events.append("image") or b"png"), \
                patch.object(self.vm, "lima", side_effect=lambda *args, **kwargs:
                             events.append("transfer") or subprocess.CompletedProcess([], 0, path)):
            target = helper.capture(self.vm.root)
            self.vm.dispatch("paste-image", ["cmux"], clipboard_target=target)
        self.assertEqual(events, ["capture", "image", "transfer", "deliver"])
        helper.deliver.assert_called_once_with(self.vm.root, ("surface", "generation"), path.decode())

    def test_clipboard_receiver_writes_private_unique_images_and_rejects_non_images(self):
        import sys
        # Use a fixture-specific directory instead of the real user's /tmp inbox.
        receiver = devctl.CLIP_RECEIVER.replace('Path("/tmp")', f'Path({str(self.scratch)!r})')
        import struct
        import zlib
        def chunk(kind, payload):
            return (struct.pack(">I", len(payload)) + kind + payload
                    + struct.pack(">I", zlib.crc32(kind + payload)))
        data = (devctl.PNG_HEADER + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(b"\0" * 4)) + chunk(b"IEND", b""))
        def receive(payload):
            return subprocess.run([sys.executable, "-I", "-c", receiver], input=payload,
                                  capture_output=True)
        first = receive(data)
        self.assertEqual(first.returncode, 0, first.stderr)
        path = Path(first.stdout.decode().strip())
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.assertNotEqual(receive(data).stdout, first.stdout)
        self.assertNotEqual(receive(b"text").returncode, 0)
        self.assertNotEqual(receive(data[:-1]).returncode, 0)
        invalid = (devctl.PNG_HEADER + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                   + chunk(b"IDAT", b"not a zlib stream") + chunk(b"IEND", b""))
        self.assertNotEqual(receive(invalid).returncode, 0)
        self.assertNotEqual(receive(data + b"a" * devctl.MAX_CLIP_IMAGE).returncode, 0)
        self.assertEqual(len(list(path.parent.iterdir())), 2)
        os.utime(path, (1, 1))
        self.assertEqual(receive(data).returncode, 0)
        self.assertFalse(path.exists())

    def test_relay_clipboard_reads_raw_png_and_allows_text_only_sentinel(self):
        data = devctl.PNG_HEADER + b"synthetic"
        import base64
        with patch.object(devctl.subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 0, base64.b64encode(data), b"")) as run:
            self.assertEqual(devctl.clipboard_png(match_materialized=True), data)
            self.assertIn("dataForType($.NSPasteboardTypePNG)", run.call_args.args[0][-1])
            self.assertIn("if (true)", run.call_args.args[0][-1])
            run.return_value.stdout = b"NO_IMAGE\n"
            self.assertIsNone(devctl.clipboard_png(match_materialized=True))
            with self.assertRaises(devctl.HostError):
                devctl.clipboard_png()

    def test_clipboard_host_rejects_non_png(self):
        with patch.object(devctl.subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 0, b"dGV4dA==", b"")):
            with self.assertRaisesRegex(devctl.HostError, "Expected a PNG"):
                devctl.clipboard_png()

    def test_exec_requires_explicit_option_terminator(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            devctl.parse_args(["exec", "true"])
        self.assertEqual(devctl.parse_args(["exec", "--", "true"]).args, ["true"])


if __name__ == "__main__":
    unittest.main()
