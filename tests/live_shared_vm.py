#!/usr/bin/env python3
"""Disposable VZ shared-mode qualification. Never uses the owner's Lima instance."""
import argparse
import hashlib
import tarfile
from pathlib import Path
import subprocess
import sys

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
    # Synthetic source repository is created on the shared filesystem, then cloned by ws.
    repo = projects / "sample"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    (repo / "source.txt").write_text("initial")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Fixture", "-c",
                    "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                    "commit", "-m", "initial"],
                   check=True, capture_output=True)
    guest(driver, "ws", "register", "sample", "/home/agent/Developer/sample")
    guest(driver, "ws", "start", "sample", "test-task")
    checkout = projects / ".devbox-workspaces/test-task/checkout"
    require((checkout / ".git").is_dir(), "Shared clone is not independently portable")
    require(subprocess.check_output(["git", "-C", str(checkout), "branch", "--show-current"]).strip()
            == b"workspace/test-task", "Wrong task branch")
    guest(driver, "ws", "run", "test-task", "--", "bash", "-ec",
          'test "$CARGO_TARGET_DIR" = "$HOME/.local/share/agent-workspace-cache/test-task/cargo-target"; '
          'test "$UV_PROJECT_ENVIRONMENT" = "$HOME/.local/share/agent-workspace-cache/test-task/venv"; '
          'test "$PYTHONPYCACHEPREFIX" = "$HOME/.local/share/agent-workspace-cache/test-task/pycache"; '
          'printf guest > source.txt; printf cache > "$CARGO_TARGET_DIR/probe"')
    guest(driver, "ws", "run", "test-task", "--", "/usr/bin/python3", "-c",
          'import os; assert os.getcwd() == os.environ["PWD"] == '
          '"/mnt/devbox-shared/.devbox-workspaces/test-task/checkout"')
    require((checkout / "source.txt").read_text() == "guest", "Managed write not visible on Mac")
    require(not (checkout.parent / "cache").exists(), "Guest cache leaked into host share")
    (checkout / "host-edit.txt").write_text("host")
    require(guest(driver, "ws", "run", "test-task", "--", "cat", "host-edit.txt").stdout == b"host",
            "Native editor change not visible in task")
    destination = home / "recovered.bin"
    result = dev(driver, "pull-file", "/home/agent/Developer/from-mac.bin", str(destination))
    require(destination.read_bytes() == payload and hashlib.sha256(payload).hexdigest().encode() in result.stdout,
            "Transfer verification failed")
    # Exercise live task admission and ensure a second writer is refused.
    with subprocess.Popen([*driver, "exec", "--", "ws", "run", "test-task", "--",
                           "bash", "-ec", "printf 'lease-ready\\n'; sleep 8"],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as worker:
        import select
        require(select.select([worker.stdout], [], [], 30)[0], "Task lease fixture did not start")
        require(worker.stdout.readline().strip() == b"lease-ready", "Task did not acquire lease")
        require(guest(driver, "ws", "run", "test-task", "--", "true", check=False).returncode != 0,
                "Concurrent task writer was admitted")
        require(worker.wait(timeout=20) == 0, "First task failed")
    # Native Git must see and preserve both the guest's dirty data and Mac's staged data.
    subprocess.run(["git", "-C", str(checkout), "add", "host-edit.txt"], check=True)
    require(guest(driver, "git", "-C", "/mnt/devbox-shared/.devbox-workspaces/test-task/checkout",
                  "show", ":host-edit.txt").stdout == b"host", "Guest cannot read native staged file")
    guest(driver, "ws", "finish", "test-task")
    guest(driver, "ws", "clean", "--min-age-days", "0")
    require(guest(driver, "test", "!", "-e", "/home/agent/.local/share/agent-workspace-cache/test-task").returncode == 0,
            "Released cache not cleaned")
    require((checkout / "host-edit.txt").read_text() == "host", "Cleanup deleted source")
    prepare_fixture_stop(driver)
    backup = home / "shared-workspaces.tgz"
    report = dev(driver, "archive-all", str(backup))
    require(hashlib.sha256(backup.read_bytes()).hexdigest().encode() in report.stdout, "Archive digest mismatch")
    with tarfile.open(backup, "r:gz") as archive:
        require(archive.extractfile("./test-task/checkout/host-edit.txt").read() == b"host", "Backup lost host edit")
        require(archive.extractfile("./test-task/checkout/source.txt").read() == b"guest", "Backup lost guest edit")
    require(dev(driver, "archive-all", str(backup), check=False).returncode != 0, "Backup was overwritten")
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
    print("PASS shared source read/write, managed clone, local cache, transfer, restart and basic isolation")
    print("PASS live lease contention, mount-loss denial, private-path symlink denial and backup bytes")
    print("Remaining manual gates: provider sessions, native project builds and representative performance.")


if __name__ == "__main__":
    main()
