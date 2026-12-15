#!/usr/bin/env python3
"""Disposable VZ shared-mode qualification. Never uses the owner's Lima instance."""
import argparse
import hashlib
from pathlib import Path
import subprocess

from live_vm import (DEFAULT_DEVCTL, SHIM, disposable_home, dev, guest, require,
                     channels, host_loopback, no_auto_forward, rootless_container,
                     prepare_fixture_stop)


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
    projects = home / "Developer" / "Developer-vm"
    require(dev(driver, "shared-path").stdout.decode().strip() == str(projects),
            "Shared path is not the Mac Developer directory")
    payload = b"\x00host-source\xff"
    (projects / "from-mac.bin").write_bytes(payload)
    (projects / "from-mac.bin").chmod(0o600)
    (home / "private-sentinel").write_bytes(b"must not be shared")
    (projects / "outside-link").symlink_to(home / "private-sentinel")
    require(guest(driver, "cat", "/home/agent/Developer/outside-link", check=False).returncode != 0,
            "Host path outside the mount became readable through symlink")
    (projects / "outside-link").unlink()
    require(guest(driver, "cat", "/home/agent/Developer/from-mac.bin").stdout == payload,
            "Mac-to-guest bytes differ")
    guest(driver, "python3", "-c",
          "from pathlib import Path; p=Path.home()/'Developer/from-linux.bin'; p.write_bytes(b'linux'); p.rename(p.with_name('renamed.bin'))")
    require((projects / "renamed.bin").read_bytes() == b"linux", "Guest-to-Mac rename/write failed")
    (projects / "renamed.bin").write_bytes(b"host changed")
    require(guest(driver, "cat", "/home/agent/Developer/renamed.bin").stdout == b"host changed",
            "Host cannot edit a guest-created file")
    guest(driver, "rm", "/home/agent/Developer/renamed.bin")
    require(not (projects / "renamed.bin").exists(), "Guest deletion not visible on host")
    (projects / "renamed.bin").write_bytes(b"linux")
    destination = home / "recovered.bin"
    result = dev(driver, "pull-file", "/home/agent/Developer/from-mac.bin", str(destination))
    require(destination.read_bytes() == payload and hashlib.sha256(payload).hexdigest().encode() in result.stdout,
            "Transfer verification failed")
    # Remove only this disposable mount through its trusted admin channel, never the owner VM.
    env = {"HOME": str(home / ".devbox/home"), "LIMA_HOME": str(home / ".devbox/lima"),
           "PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"}
    admin = ["/opt/homebrew/bin/limactl", "shell", "--workdir=/", "agent", "--", "sudo", "-n"]
    subprocess.run([*admin, "umount", "/mnt/devbox-shared"], env=env, check=True, timeout=30)
    try:
        require(guest(driver, "true", check=False).returncode != 0, "Missing mount admitted workload")
    finally:
        subprocess.run([*admin, "mount", "/mnt/devbox-shared"], env=env, check=True, timeout=30)
    prepare_fixture_stop(driver)
    dev(driver, "stop", timeout=180)
    dev(driver, "up", timeout=1800)
    dev(driver, "qualify", timeout=600)
    require(guest(driver, "cat", "/home/agent/Developer/renamed.bin").stdout == b"linux", "Shared source lost after restart")
    print("PASS shared source read/write, transfer, restart and basic isolation")
    print("PASS mount-loss denial and private-path symlink denial")
    print("Remaining manual gates: provider sessions, native project builds and representative performance.")


if __name__ == "__main__":
    main()
