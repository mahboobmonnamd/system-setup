"""Exercise the exact fixed guest recovery program against synthetic /proc data."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("devctl_recovery", str(ROOT / "scripts/devctl"))
spec = importlib.util.spec_from_loader(loader.name, loader)
devctl = importlib.util.module_from_spec(spec)
loader.exec_module(devctl)
BOOT = "00000000-1111-2222-3333-444444444444"


class RecoveryProbeTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.proc = Path(scratch.name) / "proc"
        boot = self.proc / "sys/kernel/random/boot_id"
        boot.parent.mkdir(parents=True)
        boot.write_text(BOOT + "\n")
        (self.proc / "uptime").write_text("1000.00 500.00\n")

    def process(self, pid, uid=1001, start=100, name="worker", state="S", cgroup="", parent=1):
        path = self.proc / str(pid)
        path.mkdir()
        (path / "status").write_text(f"Uid:\t{uid}\t{uid}\t{uid}\t{uid}\nState:\t{state}\nPPid:\t{parent}\n")
        (path / "stat").write_text(f"{pid} ({name}) {state} {parent} " + "0 " * 17 + str(start) + "\n")
        (path / "comm").write_text(name + "\n")
        (path / "cgroup").write_text(cgroup)

    def execute(self, script, args=()):
        # Substitute only the synthetic proc mount. All selection, identity and
        # privilege-drop logic still runs from the exact shipped guest program.
        with patch.object(pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=1001, pw_gid=1001)), \
                patch.object(sys, "argv", ["-c", *args]), contextlib.redirect_stdout(io.StringIO()) as out:
            exec(script.replace('"/proc', '"' + str(self.proc)), {})
        return out.getvalue()

    def test_inventory_matches_gate_and_never_prints_command_line(self):
        self.process(100, name="worker)", parent=200)
        (self.proc / "100/cmdline").write_bytes(b"secret-token")
        self.process(101, uid=12345, cgroup="0::/user.slice/user-1001.slice/container")
        self.process(102, uid=0)
        self.process(103, state="Z")
        self.assertEqual(self.execute(devctl.IDLE_PROBE).strip(), "100 101")
        raw = self.execute(devctl.RECOVERY_PROBE)
        self.assertNotIn("secret-token", raw)
        rows = json.loads(raw)
        self.assertEqual([row["pid"] for row in rows], [100, 101])
        self.assertEqual(rows[0]["token"], f"100:{BOOT}:100")
        self.assertEqual(rows[0]["name"], "worker)")
        self.assertEqual(rows[0]["ppid"], 200)
        self.assertGreater(rows[0]["seconds"], 0)
        self.assertIsNone(rows[1]["token"])

    def test_systemd_executor_pam_helper_requires_exact_root_managed_identity(self):
        group = "0::/user.slice/user-1001.slice/user@1001.service/init.scope"
        self.process(100, name="systemd", parent=1, cgroup=group)
        self.process(101, name="(sd-pam)", parent=100, cgroup=group)
        self.process(102, name="systemd-executor", parent=100, cgroup=group)
        self.process(103, name="(sd-pam)", parent=100, cgroup=group + "/untrusted")
        self.process(104, name="(sd-pam)", parent=99, cgroup=group)
        self.process(105, name="(sd-pam)", parent=100, cgroup=group)
        # A process with a mixed UID is never the expected dropped PAM child.
        (self.proc / "105/status").write_text("Uid:\t1001\t0\t1001\t1001\nState:\tS\nPPid:\t100\n")
        self.process(106, name="(sd-pam)", parent=100, cgroup=group)
        (self.proc / "100/cmdline").write_bytes(b"/usr/lib/systemd/systemd\0--user\0")
        original_stat, original_readlink = Path.stat, os.readlink

        def stat_path(path, *args, **kwargs):
            if path.name == "exe" and path.parent.parent == self.proc:
                return SimpleNamespace(st_uid=1001 if path.parent.name == "106" else 0)
            return original_stat(path, *args, **kwargs)

        def readlink(path, *args, **kwargs):
            path = Path(path)
            if path.name == "exe" and path.parent.parent == self.proc:
                return "/usr/lib/systemd/systemd" if path.parent.name == "100" else "/usr/lib/systemd/systemd-executor"
            return original_readlink(path, *args, **kwargs)

        result = subprocess.CompletedProcess([], 0, b"100\n", b"")
        with patch.object(Path, "stat", autospec=True, side_effect=stat_path), \
                patch.object(os, "readlink", side_effect=readlink), \
                patch.object(subprocess, "run", return_value=result) as unit:
            self.assertEqual(self.execute(devctl.IDLE_PROBE).strip(), "102 103 104 105 106")
            self.assertEqual([row["pid"] for row in json.loads(self.execute(devctl.RECOVERY_PROBE))],
                             [102, 103, 104, 105, 106])
            unit.assert_called_with(["/usr/bin/systemctl", "show", "--property=MainPID",
                                    "--value", "user@1001.service"],
                                    capture_output=True, timeout=3, check=True)
            # A reparented or spoofed process is not the root unit's MainPID.
            result.stdout = b"999\n"
            self.assertIn("101", self.execute(devctl.IDLE_PROBE).split())
            result.stdout = b"100\n"
            (self.proc / "100/status").write_text("Uid:\t1001\t1001\t1001\t1001\nState:\tS\nPPid:\t2\n")
            self.assertIn("101", self.execute(devctl.IDLE_PROBE).split())
            (self.proc / "100/status").write_text("Uid:\t1001\t1001\t1001\t1001\nState:\tS\nPPid:\t1\n")
            (self.proc / "100/cmdline").write_bytes(b"systemd\0--user\0")
            self.assertIn("101", self.execute(devctl.IDLE_PROBE).split())
            (self.proc / "100/cmdline").write_bytes(b"/usr/lib/systemd/systemd\0--user\0")
            unit.side_effect = subprocess.TimeoutExpired(["systemctl"], 3)
            self.assertIn("101", self.execute(devctl.IDLE_PROBE).split())

    def test_signal_pins_target_and_drops_privileges_before_sigterm(self):
        self.process(100)
        calls = []
        with patch.object(os, "pidfd_open", create=True, side_effect=lambda pid: calls.append(("open", pid)) or 99), \
                patch.object(os, "setgroups", side_effect=lambda groups: calls.append(("groups", groups))), \
                patch.object(os, "setresgid", create=True, side_effect=lambda *ids: calls.append(("gid", ids))), \
                patch.object(os, "setresuid", create=True, side_effect=lambda *ids: calls.append(("uid", ids))), \
                patch.object(signal, "pidfd_send_signal", create=True, side_effect=lambda *args: calls.append(("signal", args))), \
                patch.object(os, "close", side_effect=lambda fd: calls.append(("close", fd))):
            self.assertEqual(self.execute(devctl.RECOVERY_PROBE, [f"100:{BOOT}:100"]).strip(), "SIGTERM sent")
        self.assertEqual(calls, [("open", 100), ("groups", []), ("gid", (1001,)*3),
                                 ("uid", (1001,)*3), ("signal", (99, signal.SIGTERM)), ("close", 99)])

    def test_refuses_stale_boot_start_and_non_agent_targets(self):
        self.process(100)
        self.process(101, uid=0, cgroup="0::/user.slice/user-1001.slice/unit")
        self.process(102, state="Z")
        self.process(103)
        (self.proc / "103/status").write_text("Uid:\t1001\t0\t1001\t1001\nState:\tS\n")
        self.process(104, uid=2000)
        for token in (f"100:{BOOT}:99", f"100:{'a'*36}:100", f"101:{BOOT}:100",
                      f"102:{BOOT}:100", f"103:{BOOT}:100", f"104:{BOOT}:100", f"1:{BOOT}:100"):
            with self.subTest(token=token), \
                    patch.object(os, "pidfd_open", create=True, return_value=99), \
                    patch.object(os, "close"), patch.object(os, "setgroups") as groups, \
                    patch.object(signal, "pidfd_send_signal", create=True) as send:
                with self.assertRaises(SystemExit):
                    self.execute(devctl.RECOVERY_PROBE, [token])
                groups.assert_not_called()
                send.assert_not_called()

    def test_disappearing_pidfd_does_not_fallback_to_numeric_kill(self):
        self.process(100)
        with patch.object(os, "pidfd_open", create=True, side_effect=ProcessLookupError), \
                patch.object(os, "kill") as kill, \
                patch.object(signal, "pidfd_send_signal", create=True) as send:
            with self.assertRaises(ProcessLookupError):
                self.execute(devctl.RECOVERY_PROBE, [f"100:{BOOT}:100"])
            kill.assert_not_called()
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
