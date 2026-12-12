#!/usr/bin/env python3
"""Disposable VZ shared-mode qualification. Never uses the owner's Lima instance."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys

from live_vm import DEFAULT_DEVCTL, SHIM, disposable_home, dev, guest, require, channels, host_loopback, no_auto_forward, rootless_container


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--disposable", action="store_true")
    args = parser.parse_args()
    if not args.disposable:
        parser.error("--disposable required")
    home = disposable_home(args.home)
    driver = ["/usr/bin/python3", "-I", "-c", SHIM, str(home), str(DEFAULT_DEVCTL)]
    dev(driver, "up", "--shared", "--cpus", "4", "--memory-gib", "4", "--disk-gib", "30", timeout=1800)
    dev(driver, "qualify", timeout=600)
    channels(driver)
    host_loopback(driver)
    no_auto_forward(driver)
    rootless_container(driver)
    share = home / "Developer/agent-shared"
    projects = share / "projects"
    payload = b"\x00host-source\xff"
    (projects / "from-mac.bin").write_bytes(payload)
    require(guest(driver, "cat", "/home/agent/Developer/from-mac.bin").stdout == payload,
            "Mac-to-guest bytes differ")
    guest(driver, "python3", "-c",
          "from pathlib import Path; p=Path.home()/'Developer/from-linux.bin'; p.write_bytes(b'linux'); p.rename(p.with_name('renamed.bin'))")
    require((projects / "renamed.bin").read_bytes() == b"linux", "Guest-to-Mac rename/write failed")
    # Synthetic source repository is created on the shared filesystem, then cloned by ws.
    repo = projects / "sample"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    (repo / "source.txt").write_text("initial")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Fixture", "-c",
                    "user.email=fixture@example.invalid", "commit", "-m", "initial"],
                   check=True, capture_output=True)
    guest(driver, "ws", "register", "sample", "/home/agent/Developer/sample")
    guest(driver, "ws", "start", "sample", "test-task")
    checkout = share / "workspaces/test-task/checkout"
    require((checkout / ".git").is_dir(), "Shared clone is not independently portable")
    require(subprocess.check_output(["git", "-C", str(checkout), "branch", "--show-current"]).strip()
            == b"workspace/test-task", "Wrong task branch")
    guest(driver, "ws", "run", "test-task", "--", "bash", "-ec",
          'test "$CARGO_TARGET_DIR" = "$HOME/.local/share/agent-workspace-cache/test-task/cargo-target"; '
          'printf guest > source.txt; printf cache > "$CARGO_TARGET_DIR/probe"')
    require((checkout / "source.txt").read_text() == "guest", "Managed write not visible on Mac")
    require(not (checkout.parent / "cache").exists(), "Guest cache leaked into host share")
    (checkout / "host-edit.txt").write_text("host")
    require(guest(driver, "ws", "run", "test-task", "--", "cat", "host-edit.txt").stdout == b"host",
            "Native editor change not visible in task")
    destination = home / "recovered.bin"
    result = dev(driver, "pull-file", "/home/agent/Developer/from-mac.bin", str(destination))
    require(destination.read_bytes() == payload and hashlib.sha256(payload).hexdigest().encode() in result.stdout,
            "Transfer verification failed")
    guest(driver, "ws", "finish", "test-task")
    guest(driver, "ws", "clean", "--min-age-days", "0")
    require(guest(driver, "test", "!", "-e", "/home/agent/.local/share/agent-workspace-cache/test-task").returncode == 0,
            "Released cache not cleaned")
    require((checkout / "host-edit.txt").read_text() == "host", "Cleanup deleted source")
    dev(driver, "stop", timeout=180)
    dev(driver, "up", timeout=1800)
    dev(driver, "qualify", timeout=600)
    require(guest(driver, "cat", "/home/agent/Developer/renamed.bin").stdout == b"linux", "Shared source lost after restart")
    print("PASS shared source read/write, managed clone, local cache, transfer, restart and basic isolation")
    print("Additional manual gates: case collision/symlink, mount-loss, lease concurrency, backup and native build compatibility.")


if __name__ == "__main__":
    main()
