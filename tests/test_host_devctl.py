import contextlib
import gzip
import importlib.machinery
import io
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
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.vm = devctl.ManagedVM(Path(home.name))
        self.vm.mount = Path(home.name) / "mounted"
        self.vm.mount.mkdir(mode=0o700)
        self.vm.lima_home.mkdir(mode=0o700)

    def test_host_state_and_sparse_image_require_private_permissions(self):
        self.vm.root.mkdir(mode=0o700)
        for mode in (0o750, 0o705):
            with self.subTest(directory_mode=mode):
                self.vm.root.chmod(mode)
                with self.assertRaisesRegex(devctl.HostError, "permissions"):
                    with self.vm.lock("status"):
                        pass
        self.vm.root.chmod(0o700)
        self.vm.image.write_bytes(b"synthetic image")
        for mode in (0o640, 0o604):
            with self.subTest(image_mode=mode):
                self.vm.image.chmod(mode)
                with patch.object(self.vm, "disk_image") as disk_image:
                    with self.assertRaisesRegex(devctl.HostError, "permissions"):
                        self.vm.mounted()
                disk_image.assert_not_called()

    def test_backing_disk_reserves_full_growth(self):
        with patch.object(devctl.shutil, "disk_usage") as disk_usage:
            disk_usage.return_value.free = 65 * devctl.GIB - 1
            with self.assertRaisesRegex(devctl.HostError, "65 GiB"):
                self.vm.require_headroom()
            disk_usage.return_value.free += 1
            self.vm.require_headroom()

    def test_resource_presets_are_bounded_and_reject_unknown_profiles(self):
        self.assertEqual(self.vm.resource_profile("small"), {"cpus": 2, "memory_gib": 6, "disk_gib": 30})
        self.assertEqual(self.vm.resource_profile("standard"), {"cpus": 4, "memory_gib": 8, "disk_gib": 30})
        self.assertEqual(self.vm.resource_profile("large"), {"cpus": 6, "memory_gib": 12, "disk_gib": 40})
        with self.assertRaisesRegex(devctl.HostError, "Unsupported resource profile"):
            self.vm.resource_profile("unbounded")
        self.assertEqual(devctl.parse_args(["configure", "small"]).profile, "small")
        with self.assertRaises(SystemExit):
            devctl.parse_args(["configure", "unbounded"])

    def test_configure_before_creation_persists_only_an_allowlisted_profile(self):
        self.vm.configure("large")
        self.assertEqual(self.vm.read_resource_profile(), "large")
        self.assertEqual((self.vm.mount / "resources.profile").stat().st_mode & 0o777, 0o600)

    def test_new_instance_uses_the_selected_bounded_profile(self):
        self.vm.template = self.vm.mount / "template"
        self.vm.template.write_bytes(b"trusted template")
        self.vm.instance_dir.mkdir(mode=0o700)
        self.vm.write_resource_profile("large")

        def create(*args, **kwargs):
            config = self.vm.instance_dir / "lima.yaml"
            config.write_bytes(b"large config")
            config.chmod(0o600)
            return subprocess.CompletedProcess(["limactl"], 0, b"", b"")

        with patch.object(self.vm, "lima", side_effect=create) as lima:
            self.vm.create()
        command = lima.call_args.args
        self.assertEqual(command[0:4], ("create", "--tty=false", "--name", "agent"))
        self.assertIn("--cpus", command)
        self.assertIn("6", command)
        self.assertIn("--memory", command)
        self.assertIn("12", command)
        self.assertIn("--disk", command)
        self.assertIn("40", command)
        self.assertTrue(self.vm.check_config())

    def test_existing_instance_configuration_migrates_only_while_stopped(self):
        self.vm.template = self.vm.mount / "template"
        self.vm.template.write_bytes(b"trusted template")
        self.vm.instance_dir.mkdir(mode=0o700)
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(b"standard config")
        config.chmod(0o600)
        stamp = self.vm.mount / "instance.sha256"
        stamp.write_text(devctl.digest(self.vm.template.read_bytes()) + " " +
                         devctl.digest(config.read_bytes()))
        stamp.chmod(0o600)

        def edit(*args, **kwargs):
            config.write_bytes(b"small config")
            return subprocess.CompletedProcess(["limactl"], 0, b"", b"")

        with patch.object(self.vm, "state", return_value="Stopped"), \
                patch.object(self.vm, "lima", side_effect=edit) as lima:
            self.vm.configure("small")
        command = lima.call_args.args
        self.assertEqual(command[:2], ("edit", "--tty=false"))
        self.assertIn("--cpus", command)
        self.assertIn("2", command)
        self.assertIn("--memory", command)
        self.assertIn("--disk", command)
        self.assertEqual(self.vm.read_resource_profile(), "small")
        self.assertTrue(self.vm.check_config())

    def earlier_instance(self):
        """A guest created from the template that predates AMD64 translation."""
        self.vm.instance_dir.mkdir(mode=0o700)
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(b"earlier config")
        config.chmod(0o600)
        stamp = self.vm.mount / "instance.sha256"
        stamp.write_text(devctl.EARLIER_TEMPLATES[0] + " " + devctl.digest(config.read_bytes()))
        stamp.chmod(0o600)
        return config

    def test_missing_rosetta_is_reported_before_lima_tries_to_install_it(self):
        version = subprocess.CompletedProcess(["limactl"], 0, b"limactl version 2.3.0\n", b"")
        with patch.object(self.vm, "lima", return_value=version):
            with patch.object(devctl, "ROSETTA_RUNTIME", Path("/nonexistent/libRosettaRuntime")), \
                    self.assertRaisesRegex(devctl.HostError, "softwareupdate --install-rosetta"):
                self.vm.require_lima_version()
            with patch.object(devctl, "ROSETTA_RUNTIME", Path(__file__)):
                self.vm.require_lima_version()

    def test_guest_from_an_earlier_template_stays_usable_and_is_not_silently_edited(self):
        self.earlier_instance()
        with patch.object(self.vm, "lima") as lima:
            self.assertTrue(self.vm.check_config())
        lima.assert_not_called()
        self.assertTrue(self.vm.template_outdated())

    def test_edited_earlier_guest_is_still_rejected(self):
        self.earlier_instance().write_bytes(b"tampered")
        with self.assertRaisesRegex(devctl.HostError, "drifted"):
            self.vm.check_config()

    def test_configure_upgrades_an_earlier_guest_to_the_reviewed_template(self):
        config = self.earlier_instance()

        def edit(*args, **kwargs):
            config.write_bytes(b"upgraded config")
            return subprocess.CompletedProcess(["limactl"], 0, b"", b"")

        with patch.object(self.vm, "state", return_value="Stopped"), \
                patch.object(self.vm, "lima", side_effect=edit) as lima:
            self.vm.configure("standard")
        self.assertIn(".vmOpts.vz.rosetta.enabled = true", lima.call_args.args)
        self.assertFalse(self.vm.template_outdated())
        self.assertTrue(self.vm.check_config())

    def test_template_enables_only_the_translation_share(self):
        template = (ROOT / "vm/lima.yaml").read_text()
        self.assertRegex(template, r"rosetta:\n      enabled: true\n      binfmt: false")
        self.assertIn("mounts: []", template)
        self.assertNotIn(devctl.digest(template.encode()), devctl.EARLIER_TEMPLATES)

    def test_resource_migration_rejects_running_vm_and_disk_shrink(self):
        self.vm.template = self.vm.mount / "template"
        self.vm.template.write_bytes(b"trusted template")
        self.vm.instance_dir.mkdir(mode=0o700)
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(b"standard config")
        config.chmod(0o600)
        stamp = self.vm.mount / "instance.sha256"
        stamp.write_text(devctl.digest(self.vm.template.read_bytes()) + " " +
                         devctl.digest(config.read_bytes()))
        stamp.chmod(0o600)
        with patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "Stop"):
                self.vm.configure("small")
        lima.assert_not_called()

        self.vm.write_resource_profile("large")
        self.vm.record_instance_config()
        with patch.object(self.vm, "state", return_value="Stopped"), \
                patch.object(self.vm, "lima") as lima:
            with self.assertRaisesRegex(devctl.HostError, "shrink"):
                self.vm.configure("standard")
        lima.assert_not_called()

    def test_interrupted_resource_migration_can_resume_without_opening_admission(self):
        self.vm.template = self.vm.mount / "template"
        self.vm.template.write_bytes(b"trusted template")
        self.vm.instance_dir.mkdir(mode=0o700)
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(b"standard config")
        config.chmod(0o600)
        stamp = self.vm.mount / "instance.sha256"
        stamp.write_text(devctl.digest(self.vm.template.read_bytes()) + " " +
                         devctl.digest(config.read_bytes()))
        stamp.chmod(0o600)

        def interrupted_edit(*args, **kwargs):
            config.write_bytes(b"partially edited config")
            raise subprocess.CalledProcessError(1, ["limactl", "edit"])

        with patch.object(self.vm, "state", return_value="Stopped"), \
                patch.object(self.vm, "lima", side_effect=interrupted_edit):
            with self.assertRaises(subprocess.CalledProcessError):
                self.vm.configure("small")
        self.assertEqual((self.vm.mount / "resources.pending").read_text(), "small\n")
        with self.assertRaisesRegex(devctl.HostError, "resume"):
            self.vm.check_config()

        def retry_edit(*args, **kwargs):
            config.write_bytes(b"small config")
            return subprocess.CompletedProcess(["limactl"], 0, b"", b"")

        with patch.object(self.vm, "state", return_value="Stopped"), \
                patch.object(self.vm, "lima", side_effect=retry_edit):
            self.vm.configure("small")
        self.assertFalse((self.vm.mount / "resources.pending").exists())
        self.assertTrue(self.vm.check_config())

    def test_pending_migration_still_allows_status_and_detach_for_cold_backup(self):
        self.vm.root.mkdir(mode=0o700)
        self.vm.instance_dir.mkdir(mode=0o700)
        pending = self.vm.mount / "resources.pending"
        pending.write_text("small\n")
        pending.chmod(0o600)
        stopped = subprocess.CompletedProcess(["limactl"], 0, b'{"name":"agent","status":"Stopped"}\n', b"")
        output = io.StringIO()
        with patch.object(self.vm, "mounted", return_value=True), \
                patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "lima", return_value=stopped), \
                patch.object(self.vm, "disk_image") as disk_image, \
                contextlib.redirect_stdout(output):
            self.vm.dispatch("status", [])
            self.vm.lima_home.mkdir(mode=0o700, exist_ok=True)
            self.vm.dispatch("stop", [])
        self.assertIn("resource migration to small is incomplete", output.getvalue())
        disk_image.assert_called_once_with("detach", str(self.vm.mount))
        self.assertTrue(pending.exists())

    def test_force_stop_ends_a_runaway_session_and_ordinary_stop_refuses(self):
        self.vm.root.mkdir(mode=0o700)
        with self.vm.lock("shell"):
            with self.assertRaisesRegex(devctl.HostError, "stop --force"):
                with self.vm.lock("stop"):
                    pass
            with self.vm.lock("stop", force=True):
                with self.assertRaisesRegex(devctl.HostError, "active"):
                    with self.vm.lock("up"):
                        pass
        with self.vm.lock("up"):
            with self.assertRaisesRegex(devctl.HostError, "active"):
                with self.vm.lock("stop", force=True):
                    pass
        self.assertTrue(devctl.parse_args(["stop", "--force"]).force)
        self.assertFalse(devctl.parse_args(["stop"]).force)

    def test_force_stop_kills_an_unresponsive_guest_even_with_drifted_config(self):
        self.vm.root.mkdir(mode=0o700)
        self.vm.instance_dir.mkdir(mode=0o700)
        states = iter(["Running", "Stopped"])
        calls = []

        def lima(*args, **kwargs):
            calls.append(args)
            if args[:1] == ("list",):
                return subprocess.CompletedProcess(args, 0, b'{"name":"agent","status":"%s"}\n'
                                                   % next(states).encode(), b"")
            if args == ("stop", "agent"):
                raise subprocess.CalledProcessError(1, ["limactl", "stop"])
            return subprocess.CompletedProcess(args, 0, b"", b"")

        with patch.object(self.vm, "prepare_layout"), patch.object(self.vm, "lima", side_effect=lima), \
                patch.object(self.vm, "disk_image") as disk_image, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.vm.lock("stop", force=True):
                self.vm.stop(force=True)
        self.assertIn(("stop", "--force", "agent"), calls)
        disk_image.assert_called_once_with("detach", str(self.vm.mount))

    def test_run_attaches_a_terminal_to_a_leased_task_only(self):
        parsed = devctl.parse_args(["run", "feature", "--", "claude", "--resume"])
        self.assertEqual((parsed.task, parsed.args), ("feature", ["claude", "--resume"]))
        for bad in (["run", "../x", "--", "true"], ["run", "feature", "true"], ["run", "feature", "--"]):
            with self.subTest(bad=bad), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                devctl.parse_args(bad)
        with patch.object(self.vm, "mounted", return_value=True), patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "require_ready", return_value="1001"), \
                patch.object(self.vm, "run_agent", return_value=7) as run_agent:
            self.assertEqual(self.vm.dispatch("run", ["claude"], task="feature"), 7)
        run_agent.assert_called_once_with(
            ["/usr/local/bin/guest-workspace", "run", "feature", "--", "claude"], "1001", interactive=True)

    def test_archive_writes_a_private_verified_file_and_never_overwrites(self):
        destination = self.vm.mount / "task.tar.gz"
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
                    self.vm.archive("task", self.vm.mount / name, "1001")
                self.assertFalse((self.vm.mount / name).exists())

    def test_sessions_cannot_start_while_a_forced_stop_runs(self):
        self.vm.root.mkdir(mode=0o700)
        with self.vm.lock("stop", force=True):
            with self.assertRaisesRegex(devctl.HostError, "active"):
                with self.vm.lock("run"):
                    pass

    def test_multiplexer_settings_do_not_force_reprovisioning(self):
        base = {"provision.sh": b"a", "herdr.toml": b"one"}
        self.assertEqual(self.vm.provision_digest(base), self.vm.provision_digest({**base, "herdr.toml": b"two"}))
        self.assertNotEqual(self.vm.provision_digest(base), self.vm.provision_digest({**base, "provision.sh": b"b"}))

    def test_archive_works_on_a_running_guest_that_needs_reprovisioning(self):
        with patch.object(self.vm, "mounted", return_value=True), patch.object(self.vm, "prepare_layout"), \
                patch.object(self.vm, "state", return_value="Running"), \
                patch.object(self.vm, "require_ready", side_effect=devctl.HostError("provision")), \
                patch.object(self.vm, "archive") as archive, \
                patch.object(self.vm, "agent_uid", return_value="1001"):
            self.vm.dispatch("archive", [], task="task", destination=Path("/x"))
        archive.assert_called_once_with("task", Path("/x"), "1001")

    def test_pending_migration_can_be_rolled_back_to_the_previous_profile(self):
        self.vm.template = self.vm.mount / "template"
        self.vm.template.write_bytes(b"trusted template")
        self.vm.instance_dir.mkdir(mode=0o700)
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(b"standard config")
        config.chmod(0o600)
        self.vm.record_instance_config()
        pending = self.vm.mount / "resources.pending"
        pending.write_text("small\n")
        pending.chmod(0o600)
        with patch.object(self.vm, "state", return_value="Stopped"), patch.object(self.vm, "lima") as lima, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(devctl.HostError, "standard"):
                self.vm.configure("large")
            self.vm.configure("standard")
        self.assertIn("4", lima.call_args.args)
        self.assertFalse(pending.exists())
        self.assertTrue(self.vm.check_config())

    def test_failed_rollback_keeps_the_original_migration_resumable(self):
        self.vm.template = self.vm.mount / "template"
        self.vm.template.write_bytes(b"trusted template")
        self.vm.instance_dir.mkdir(mode=0o700)
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(b"grown config")
        config.chmod(0o600)
        self.vm.record_instance_config()
        pending = self.vm.mount / "resources.pending"
        pending.write_text("large\n")
        pending.chmod(0o600)
        refusal = subprocess.CalledProcessError(1, ["limactl", "edit"])
        with patch.object(self.vm, "state", return_value="Stopped"), \
                patch.object(self.vm, "lima", side_effect=refusal):
            with self.assertRaises(subprocess.CalledProcessError):
                self.vm.configure("standard")
        self.assertEqual(pending.read_text(), "large\n")
        with patch.object(self.vm, "state", return_value="Stopped"), patch.object(self.vm, "lima"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.vm.configure("large")
        self.assertFalse(pending.exists())

    def test_interrupted_first_creation_is_discarded_only_before_first_boot(self):
        self.vm.instance_dir.mkdir(mode=0o700)
        journal = self.vm.mount / "creating"
        journal.write_text("agent\n")
        journal.chmod(0o600)
        with patch.object(self.vm, "lima") as lima, contextlib.redirect_stderr(io.StringIO()):
            self.vm.discard_unfinished_creation()
        lima.assert_called_once_with("delete", "--force", "agent")
        self.assertFalse(journal.exists())
        stamp = self.vm.mount / "instance.sha256"
        stamp.write_text("sealed")
        stamp.chmod(0o600)
        journal.write_text("agent\n")
        journal.chmod(0o600)
        with patch.object(self.vm, "lima") as lima:
            self.vm.discard_unfinished_creation()
        lima.assert_not_called()
        self.assertFalse(journal.exists())

    def test_backup_copies_a_detached_image_privately_and_never_overwrites(self):
        self.vm.root.mkdir(mode=0o700)
        self.vm.image.write_bytes(b"synthetic image" * 1000)
        self.vm.image.chmod(0o600)
        destination = self.vm.mount / "copy.sparseimage"
        with patch.object(self.vm, "mounted", return_value=True):
            with self.assertRaisesRegex(devctl.HostError, "stop"):
                self.vm.dispatch("backup", [], destination=destination)
        with patch.object(self.vm, "mounted", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            self.vm.dispatch("backup", [], destination=destination)
            with self.assertRaises(FileExistsError):
                self.vm.dispatch("backup", [], destination=destination)
        self.assertEqual(destination.read_bytes(), self.vm.image.read_bytes())
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        self.assertIn(devctl.digest(destination.read_bytes()), printed.getvalue())

    def test_dotfile_stow_accepts_the_links_made_by_host_config(self):
        if not shutil.which("stow"):
            self.skipTest("GNU stow is not installed")
        home = Path(tempfile.mkdtemp(dir=self.vm.mount)).resolve()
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
        self.assertEqual(env["XDG_CACHE_HOME"], str(self.vm.mount / "cache"))
        self.assertEqual(env["TMPDIR"], str(self.vm.mount / "tmp"))
        self.assertTrue(env["SSH"].startswith("/usr/bin/ssh "))
        for key in hostile.keys() - {"LIMA_HOME", "TMPDIR", "XDG_CACHE_HOME", "SSH"}:
            self.assertNotIn(key, env)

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

    def test_foreign_instance_is_rejected(self):
        (self.vm.lima_home / "foreign").mkdir(mode=0o700)
        with self.assertRaisesRegex(devctl.HostError, "foreign"):
            self.vm.check_layout()

    def test_lima_override_is_rejected(self):
        config = self.vm.lima_home / "_config"
        config.mkdir(mode=0o700)
        (config / "override.yaml").write_text("mounts: [{location: /}]")
        with self.assertRaisesRegex(devctl.HostError, "override.yaml"):
            self.vm.check_layout()

    def test_mount_and_disk_image_identity(self):
        path = str(self.vm.mount)
        data = {"images": [{"image-path": str(self.vm.image), "system-entities": [
            {"mount-point": path, "dev-entry": "/dev/disk99s1"}
        ]}]}
        self.assertTrue(self.vm.matches_mount(data))
        data["images"][0]["image-path"] = str(self.vm.image) + ".other"
        with self.assertRaisesRegex(devctl.HostError, "mountpoint"):
            self.vm.matches_mount(data)

    def test_failed_provision_cannot_admit_agent(self):
        with patch.object(self.vm, "state", return_value="Running"):
            with self.assertRaisesRegex(devctl.HostError, "provision"):
                self.vm.require_ready()

    def test_modified_template_and_instance_are_rejected(self):
        self.vm.template = self.vm.mount / "template"
        self.vm.template.write_bytes(b"trusted template")
        self.vm.instance_dir.mkdir(mode=0o700)
        config = self.vm.instance_dir / "lima.yaml"
        config.write_bytes(b"generated config")
        config.chmod(0o600)
        stamp = self.vm.mount / "instance.sha256"
        stamp.write_text(devctl.digest(self.vm.template.read_bytes()) + " " +
                         devctl.digest(config.read_bytes()))
        stamp.chmod(0o600)
        self.assertTrue(self.vm.check_config())
        config.write_bytes(b"modified config")
        with self.assertRaisesRegex(devctl.HostError, "drift"):
            self.vm.check_config()

    def test_provision_does_not_publish_before_guest_health_succeeds(self):
        assets = {"nftables.conf": b"rules", "provision.sh": b"exit 0", "workspace.py": b""}
        with patch.object(self.vm, "provision_assets", return_value=assets), \
                patch.object(self.vm, "lima"), \
                patch.object(self.vm, "ready_in_guest", side_effect=devctl.HostError("late failure")):
            with self.assertRaisesRegex(devctl.HostError, "late failure"):
                self.vm.provision()
        self.assertFalse((self.vm.mount / "provision.sha256").exists())

    def test_provision_timeout_leaves_no_admission_stamp_and_uses_guest_log(self):
        stamp = self.vm.mount / "provision.sha256"
        stamp.write_text("previous provision")
        stamp.chmod(0o600)
        failure = subprocess.TimeoutExpired(["limactl", "shell"], 900)
        assets = {"nftables.conf": b"rules", "provision.sh": b"exit 0", "workspace.py": b""}
        with patch.object(self.vm, "provision_assets", return_value=assets), \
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
        data = self.vm.mount / "guest"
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
        env = {**os.environ, "DEVCTL_TEST_HOME": str(self.vm.mount)}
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
        self.assertEqual([line for line in manifest if line and not line.startswith("#")],
                         ['brew "herdr"', 'cask "cmux"'])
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
                                 'cask "brave-browser"', 'brew "hashicorp/tap/terraform"'})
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
        self.assertNotRegex(dev, r'(?m)^cask ')

    def test_drift_check_needs_to_know_which_machine_it_is_on(self):
        result = subprocess.run(["bash", ROOT / "scripts/brew_check.sh"], capture_output=True,
                                text=True, env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("PROFILE=work", result.stderr)

    def test_host_config_links_settings_and_keeps_existing_files(self):
        home = Path(tempfile.mkdtemp(dir=self.vm.mount))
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

    def test_host_config_reports_settings_that_would_reopen_the_clipboard(self):
        for relative in (".config/ghostty/config.ghostty",
                         "Library/Application Support/com.mitchellh.ghostty/config"):
            home = Path(tempfile.mkdtemp(dir=self.vm.mount))
            override = home / relative
            override.parent.mkdir(parents=True)
            env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
            for setting, status in (("clipboard-read = allow", 1), ("  clipboard-write=allow", 1),
                                    ('clipboard-read = "deny"\n# clipboard-read = allow', 0)):
                override.write_text(setting + "\n")
                result = subprocess.run(["bash", ROOT / "scripts/host_config.sh"], env=env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, status, setting + result.stderr)
                self.assertEqual(override.read_text(), setting + "\n")
                if status:
                    self.assertIn(str(override), result.stderr)

    def test_exec_requires_explicit_option_terminator(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            devctl.parse_args(["exec", "true"])
        self.assertEqual(devctl.parse_args(["exec", "--", "true"]).args, ["true"])


if __name__ == "__main__":
    unittest.main()
