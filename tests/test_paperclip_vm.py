"""Offline sanity checks; never start a VM or install tools during unit tests."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PaperclipVMTests(unittest.TestCase):
    def test_scripts_parse(self):
        for path in ("scripts/paperclip-vm.sh", "vm/paperclip-install.sh",
                     "vm/paperclip-provision.sh"):
            subprocess.run(["bash", "-n", ROOT / path], check=True)

    def test_explicit_template_boundary(self):
        data = (ROOT / "vm/paperclip.yaml").read_text()
        for line in ("cpus: 2", "memory: 4GiB", "disk: 60GiB", "plain: true",
                     "mounts: []", "networks: []", "hostLoopback: false",
                     "portForwards: []", "forwardAgent: false", "propagateProxyEnv: false"):
            self.assertIn(line, data.splitlines() if not line.startswith(("hostLoopback", "forwardAgent")) else data)
        self.assertIn("hostResolver:\n  enabled: false", data)

    def test_no_implicit_run(self):
        script = ROOT / "scripts/paperclip-vm.sh"
        result = subprocess.run(["bash", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        result = subprocess.run(["bash", script, "delete"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        data = script.read_text()
        for setting in ("HEARTBEAT_SCHEDULER_ENABLED=false", "PAPERCLIP_BIND=loopback",
                        "CARGO_BUILD_JOBS=2", "127.0.0.1:13100:127.0.0.1:3100"):
            self.assertIn(setting, data)

    @unittest.skipUnless(Path("/usr/bin/flock").exists(), "Linux flock required")
    def test_generated_adapter_wrappers_share_nonblocking_lock(self):
        source = (ROOT / "vm/paperclip-install.sh").read_text()
        start = source.index("for agent in claude codex; do")
        end = source.index("\nif [[ ! -x $HOME/.cargo", start)
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for sub in (".local/bin", ".local/state", ".local/npm/bin"):
                (home / sub).mkdir(parents=True)
            for agent in ("claude", "codex"):
                binary = home / ".local/npm/bin" / agent
                binary.write_text("#!/bin/sh\nprintf '%s' \"$1\"\n")
                binary.chmod(0o700)
            env = dict(os.environ, HOME=directory)
            subprocess.run(["bash", "-c", source[start:end]], env=env, check=True)
            lock = home / ".local/state/paperclip-agent.lock"
            for agent in ("claude", "codex"):
                wrapper = home / ".local/bin" / agent
                blocked = subprocess.run(["/usr/bin/flock", str(lock), str(wrapper), "blocked"],
                                         env=env, capture_output=True)
                self.assertEqual(blocked.returncode, 75)
                self.assertEqual(blocked.stdout, b"")
                allowed = subprocess.run([wrapper, "with spaces"], env=env,
                                         capture_output=True, check=True)
                self.assertEqual(allowed.stdout, b"with spaces")

    def test_firewall_default_deny_and_ipv6(self):
        data = (ROOT / "vm/paperclip.nft").read_text()
        self.assertEqual(data.count("policy drop;"), 3)
        for setting in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12",
                        "meta nfproto ipv6 counter name blocked_v6 drop"):
            self.assertIn(setting, data)


if __name__ == "__main__":
    unittest.main()
