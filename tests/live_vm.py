#!/usr/bin/env python3
"""Exercise a disposable Apple Silicon VM through its trusted devctl entry point."""

import argparse
import base64
import json
import os
import pwd
from pathlib import Path
import re
import select
import socket
import stat
import subprocess
import time
import uuid


DEFAULT_DEVCTL = Path(__file__).resolve().parents[1] / "scripts/devctl"
# Replaces the home devctl reads from the password database, so a test never reaches the owner's guest.
SHIM = """
import pwd, runpy, sys
home, script = sys.argv[1:3]
real = pwd.getpwuid
pwd.getpwuid = lambda uid: pwd.struct_passwd(tuple(real(uid))[:5] + (home,) + tuple(real(uid))[6:])
sys.argv = [script, *sys.argv[3:]]
runpy.run_path(script, run_name="__main__")
"""
IMAGE = "docker.io/library/busybox@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec"


def disposable_home(value, resume=False):
    """Return a private directory that cannot be, hold or sit inside the owner's real home."""
    real = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    given = Path(value).expanduser()
    require(given.is_dir() and not given.is_symlink(), f"--home {value} is not a directory")
    home = given.resolve(strict=True)
    require(home != real and real not in home.parents and home not in real.parents,
            f"--home {home} must not be, contain or sit inside the real home {real}")
    info = home.stat()
    require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            f"--home {home} must be owned by you with mode 0700")
    if resume:
        for path in (home / ".devbox", home / ".devbox/lima", home / ".devbox/lima/agent"):
            require(path.is_dir() and not path.is_symlink() and path.stat().st_uid == os.getuid(),
                    f"Resume requires an existing owned disposable guest directory: {path}")
        require(stat.S_IMODE((home / ".devbox").stat().st_mode) == 0o700,
                "Resume requires a private disposable guest root")
    else:
        require(not any(home.iterdir()), f"--home {home} must be empty")
    socket_path = home / ".devbox/lima/agent/ssh.sock.0123456789abcdef"
    require(len(os.fsencode(socket_path)) < 104,
            f"--home {home} is too long: the Lima socket path {socket_path} would reach 104 bytes. "
            "Use a shorter directory such as one under /private/tmp.")
    return home


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def dev(driver, *args, input_bytes=b"", env=None, check=True, timeout=300):
    result = subprocess.run(
        [*driver, *args], input=input_bytes, capture_output=True, env=env, timeout=timeout,
    )
    if check and result.returncode:
        raise RuntimeError(
            f"devctl {args[0]} exited {result.returncode}: "
            f"{result.stdout.decode(errors='replace')}\n{result.stderr.decode(errors='replace')}"
        )
    return result


def guest(driver, *args, **kwargs):
    return dev(driver, "exec", "--", *args, **kwargs)


def channels(driver):
    tokens = ["spaces and tabs\t", "", "'\";$(exit 9)", "two\nlines", "--flags", "λ"]
    data = b"\x00binary\xff\r\n\x08no-terminator"
    script = """
import json
import os
import sys

for key in ("SSH_AUTH_SOCK", "OPENAI_API_KEY", "HTTPS_PROXY", "DEVBOX_TEST_SECRET"):
    if key in os.environ:
        raise SystemExit(f"Host environment leaked via {key}")
if os.environ["HOME"] != "/home/agent" or os.getcwd() != "/home/agent" or os.geteuid() == 0:
    raise SystemExit("Exec started outside the expected unprivileged guest environment")
sys.stdout.buffer.write(json.dumps(sys.argv[1:]).encode() + b"\\n" + sys.stdin.buffer.read())
sys.stderr.buffer.write(b"stderr\\x00\\xff")
raise SystemExit(37)
"""
    environment = os.environ | {
        "SSH_AUTH_SOCK": "/nonexistent/smoke-agent.sock",
        "OPENAI_API_KEY": "synthetic-smoke-value",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "DEVBOX_TEST_SECRET": "synthetic-smoke-value",
    }
    result = guest(
        driver, "python3", "-c", script, *tokens, input_bytes=data, env=environment, check=False,
    )
    argv, separator, echo = result.stdout.partition(b"\n")
    require(result.returncode == 37, f"Unexpected exit code and stderr: {result.returncode}, {result.stderr!r}")
    require(separator and json.loads(argv) == tokens, "Argument boundaries or UTF-8 changed")
    require(echo == data, "Redirected stdin/stdout changed bytes")
    require(result.stderr == b"stderr\x00\xff", "Stderr changed bytes or stream")


def host_loopback(driver):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = str(listener.getsockname()[1])
        script = """
import json
import socket
import subprocess
import sys

routes = json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "default"]))
gateways = {route["gateway"] for route in routes if "gateway" in route}
if not gateways:
    raise SystemExit("No guest default gateway available to probe")
for alias in gateways | {"192.168.5.2"}:
    try:
        with socket.create_connection((alias, int(sys.argv[1])), timeout=2):
            raise SystemExit(f"Unexpected guest connection to host test port via {alias}")
    except OSError:
        pass
"""
        guest(driver, "python3", "-c", script, port, timeout=30)
        ready, _, _ = select.select([listener], [], [], 0)
        require(not ready, "Guest connected to the host loopback listener")


def no_auto_forward(driver):
    script = """
import select
import socket

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
    listener.bind(("0.0.0.0", 0))
    listener.listen()
    with socket.create_connection(("127.0.0.1", listener.getsockname()[1]), timeout=2):
        listener.accept()[0].close()
    print(listener.getsockname()[1], flush=True)
    ready, _, _ = select.select([listener], [], [], 25)
    if ready:
        raise SystemExit("Unexpected TCP connection to guest smoke listener")
"""
    with subprocess.Popen(
        [*driver, "exec", "--", "python3", "-c", script],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as process:
        try:
            ready, _, _ = select.select([process.stdout], [], [], 30)
            require(ready, "Guest listener did not report ready")
            port_bytes = process.stdout.readline()
            require(port_bytes.strip().isdigit(), f"Guest listener did not report a port: {port_bytes!r}")
            port = int(port_bytes)
            until = time.monotonic() + 20
            while time.monotonic() < until:
                for endpoint in ("127.0.0.1", "::1"):
                    try:
                        with socket.create_connection((endpoint, port), timeout=0.5):
                            raise RuntimeError(f"Unexpected host listener or guest auto-forward on {endpoint}:{port}")
                    except OSError:
                        pass
                time.sleep(0.5)
            _, stderr = process.communicate(timeout=15)
            require(process.returncode == 0, f"Guest listener failed: {stderr!r}")
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate(timeout=30)


def rootless_container(driver):
    result = guest(driver, "podman", "info", "--format", "{{.Host.Security.Rootless}}")
    require(result.stdout.strip() == b"true", "Podman is not rootless")
    result = guest(
        driver, "podman", "run", "--rm", "--pull=missing", IMAGE,
        "sh", "-ec", '[ "$(id -u)" = 0 ]; printf rootless-container-ok',
        timeout=300,
    )
    require(result.stdout == b"rootless-container-ok", "Guest container output is unexpected")


# Multi-architecture index digests, so every run pulls the same bytes.
REGISTRY = "docker.io/library/registry@sha256:a3d8aaa63ed8681a604f1dea0aa03f100d5895b6a58ace528858a7b332415373"

MULTI_PLATFORM = r"""
set -euo pipefail
base=$1 registry_image=$2
name=smoke-$$
registry=127.0.0.1:5055
cd "$(mktemp -d -p "$XDG_CACHE_HOME")"
cleanup_registry() {
    podman stop --time 10 "$name" >/dev/null
    podman rm --volumes "$name" >/dev/null
}
trap 'cleanup_registry >/dev/null 2>&1 || true' EXIT
printf 'FROM %s\nRUN uname -m > /arch\nCMD ["cat", "/arch"]\n' "$base" > Dockerfile
podman run --detach --name "$name" --publish "$registry:5000" "$registry_image" >/dev/null
for _ in $(seq 30); do curl --fail --silent "http://$registry/v2/" >/dev/null && break; sleep 1; done

verify() {  # published reference: both platforms must pull back and execute
  for pair in amd64:x86_64 arm64:aarch64; do
    podman pull --quiet --tls-verify=false --platform "linux/${pair%:*}" "$1" >/dev/null
    [[ $(podman run --rm --pull=never --platform "linux/${pair%:*}" "$1") == "${pair#*:}" ]]
    podman untag "$1"
  done
}

podman build --quiet --platform linux/amd64,linux/arm64 --manifest "$name" . >/dev/null
podman manifest push --quiet --all --tls-verify=false "$name" "docker://$registry/podman:1"
verify "$registry/podman:1"
podman manifest rm "$name" >/dev/null
echo podman-multi-platform-ok

printf 'FROM %s\nRUN uname -m > /built\nCMD ["cat", "/built"]\n' "$base" > Dockerfile
for pair in amd64:x86_64 arm64:aarch64; do
  printf 'services:\n  check:\n    build: .\n    image: %s\n    platform: linux/%s\n' "$name-${pair%:*}:t" "${pair%:*}" > compose.yaml
  docker compose run --build --rm check 2>/dev/null | tr -d '\r' | grep -x "${pair#*:}" >/dev/null
done
docker compose down --volumes >/dev/null 2>&1
podman stop --time 10 buildx_buildkit_devbox >/dev/null  # the builder Compose started
podman rm --volumes buildx_buildkit_devbox >/dev/null
cleanup_registry
trap - EXIT
echo compose-multi-platform-build-ok
"""


COMPOSE_SERVICES = r"""
set -euo pipefail
cd "$(mktemp -d -p "$XDG_CACHE_HOME")"
trap 'docker compose down --volumes >/dev/null 2>&1' EXIT
cat > compose.yaml <<YML
services:
  web:
    image: $1
    command: sh -c 'echo service-ok > /data/index.html && httpd -f -p 8080 -h /data'
    ports: ["127.0.0.1:18080:8080"]
    volumes: ["data:/data"]
  client:
    image: $1
    command: sleep 600
volumes:
  data: {}
YML
docker compose up --detach >/dev/null 2>&1
for _ in $(seq 20); do curl --fail --silent http://127.0.0.1:18080/ >/dev/null && break; sleep 1; done
[[ $(curl --fail --silent http://127.0.0.1:18080/) == service-ok ]]
named=$(docker compose exec -T client wget -qO- http://web:8080/)
[[ $named == service-ok ]]
docker compose exec -T client nslookup github.com >/dev/null
docker compose down --volumes >/dev/null 2>&1
trap - EXIT
echo compose-services-ok
"""


def compose_services(driver):
    result = guest(driver, "bash", "-c", COMPOSE_SERVICES,
                   "compose", IMAGE, timeout=600)
    require(b"compose-services-ok" in result.stdout, f"Compose services failed: {result.stdout!r}")


def multi_platform(driver):
    result = guest(driver, "bash", "-c", MULTI_PLATFORM,
                   "multi", IMAGE, REGISTRY, timeout=900)
    for marker in (b"podman-multi-platform-ok", b"compose-multi-platform-build-ok"):
        require(marker in result.stdout, f"Missing {marker.decode()}: {result.stdout!r}")


def wait_fixture_idle(driver, timeout=60):
    """Allow asynchronous teardown, but use the real workload probe unchanged."""
    deadline = time.monotonic() + timeout
    while True:
        result = dev(driver, "recover", timeout=30)
        if b"No blocking guest workloads found." in result.stdout:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError("Disposable guest did not become idle; ordinary maintenance was not attempted.\n"
                               + result.stdout.decode(errors="replace"))
        time.sleep(min(2, max(0, deadline - time.monotonic())))


def prepare_fixture_stop(driver, timeout=60):
    # Explicitly finish the fixture's container workload before asking devctl
    # to stop. Never stop unknown containers or change the production scanner.
    containers = guest(driver, "podman", "ps", "--format", "{{.ID}} {{.Names}}")
    require(not containers.stdout.strip(),
            f"Fixture left running containers; inspect before retrying: {containers.stdout!r}")
    guest(driver, "systemctl", "--user", "stop", "podman.socket", "podman.service")
    wait_fixture_idle(driver, timeout)


def resource_limits(driver, expected_cpus, expected_memory, expected_disk):
    script = r"""
set -eu
cpus=$(nproc)
memory_kib=$(awk '$1 == "MemTotal:" { print $2 }' /proc/meminfo)
root_device=$(findmnt --noheadings --output SOURCE /)
parent=$(lsblk --nodeps --noheadings --output PKNAME "$root_device")
if [ -n "$parent" ]; then
  root_device="/dev/$parent"
fi
disk_bytes=$(lsblk --bytes --nodeps --noheadings --output SIZE "$root_device")
printf '%s %s %s\n' "$cpus" "$memory_kib" "$disk_bytes"
"""
    result = guest(driver, "bash", "-c", script)
    cpus, memory_kib, disk_bytes = map(int, result.stdout.split())
    require(cpus == expected_cpus, f"Expected {expected_cpus} CPUs, got {cpus}")
    memory_floor = (expected_memory - 0.5) * 1024**2
    require(memory_floor <= memory_kib <= expected_memory * 1024**2,
            f"Expected about {expected_memory} GiB usable memory, got {memory_kib} KiB")
    require(disk_bytes == expected_disk * 1024**3,
            f"Expected a {expected_disk} GiB root disk, got {disk_bytes} bytes")


def check_image_import(driver):
    # A one-pixel synthetic PNG; no real Mac clipboard is involved.
    data = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC")
    result = dev(driver, "paste-image", "--stdin-png", input_bytes=data)
    path = result.stdout.decode().strip()
    require(re.fullmatch(r"/tmp/devbox-images-[1-9][0-9]*/image-[0-9a-f]{32}\.png", path) is not None,
            "Invalid guest image path")
    require(guest(driver, "cat", "--", path).stdout == data, "PNG bytes were altered")
    require(guest(driver, "stat", "-c", "%a", "--", path).stdout.strip() == b"600", "Image is not private")
    guest(driver, "rm", "--", path)
    require(dev(driver, "paste-image", "--stdin-png", input_bytes=b"not PNG", check=False).returncode != 0,
            "Non-PNG image import accepted")
    print("PASS explicit PNG import through normal guest admission", flush=True)


def check_maintenance_recovery(driver, home):
    """Only on this disposable guest: simulate a pending security revision."""
    script = """
import signal, sys
from pathlib import Path
marker = Path(sys.argv[1])
def cleanup(*_):
    marker.write_text("graceful")
    raise SystemExit(0)
signal.signal(signal.SIGTERM, cleanup)
marker.write_text("running")
while True:
    signal.pause()
"""
    markers = []
    pids = []
    for _ in range(3):
        unit = "devbox-fixture-recovery-" + uuid.uuid4().hex[:12]
        marker = "/home/agent/." + unit
        guest(driver, "systemd-run", "--user", "--collect", "--unit=" + unit,
              "/usr/bin/python3", "-c", script, marker)
        for _ in range(30):
            if guest(driver, "test", "-s", marker, check=False).returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Recovery fixture did not start")
        pid = guest(driver, "systemctl", "--user", "show", "--property=MainPID", "--value", unit).stdout.strip()
        require(pid.isdigit() and int(pid) > 1, "No recovery fixture PID")
        markers.append(marker)
        pids.append(pid)
    pid = pids[0]
    stamp = home / ".devbox/provision.sha256"
    old = stamp.read_text().split()
    require(len(old) == 2, "Expected current two-digest stamp")
    # Deliberately make the disposable host's stamp stale, never mark it ready.
    pending = (old[0] + " " + ("0" if old[1][0] != "0" else "1") + old[1][1:] + "\n").encode()
    stamp.write_bytes(pending)
    for args in (("reconnect",), ("exec", "--", "true")):
        refused = dev(driver, *args, check=False)
        require(refused.returncode != 0 and b"security or infrastructure" in refused.stderr,
                "Pending security update admitted a guest command")
    refused = dev(driver, "up", check=False)
    require(refused.returncode != 0 and b"Guest processes are still active" in refused.stderr,
            "Pending update did not refuse busy guest")
    listed = dev(driver, "recover").stdout
    token = re.search(rb"(?m)^" + pid + rb" +[0-9]+ +.*? +(" + pid
                      + rb":[0-9a-f-]{36}:[0-9]+)$", listed)
    require(token is not None, f"Missing fixture target in {listed!r}")
    target = token[1].decode()
    stale = target.rsplit(":", 1)[0] + ":0"
    require(dev(driver, "recover", "--terminate", stale, "--confirm", check=False).returncode != 0,
            "Stale recovery identity was accepted")
    dev(driver, "recover", "--terminate", target, "--confirm")
    for _ in range(30):
        if target.encode() not in dev(driver, "recover").stdout:
            break
        time.sleep(1)
    else:
        raise RuntimeError("Recovery fixture did not stop")
    require(dev(driver, "recover", "--all", check=False).returncode != 0,
            "Bulk recovery accepted without confirmation")
    remaining = dev(driver, "recover").stdout
    for pid in pids[1:]:
        require(re.search(rb"(?m)^" + pid + rb" +", remaining) is not None,
                "Unconfirmed recovery stopped another fixture")
    result = dev(driver, "recover", "--all", "--confirm")
    require(b"No blocking guest workloads" in result.stdout, "Bulk recovery did not reach idle guest")
    require(stamp.read_bytes() == pending, "Recovery changed readiness stamp")
    require(dev(driver, "reconnect", check=False).returncode != 0,
            "Recovery admitted a session before maintenance")
    dev(driver, "up", timeout=1800)
    for marker in markers:
        require(guest(driver, "cat", marker).stdout == b"graceful", "SIGTERM cleanup handler did not run")
    guest(driver, "rm", "--", *markers)
    print("PASS pending security update, individual and bulk recovery, graceful termination and normal provisioning", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--devctl", type=Path, default=DEFAULT_DEVCTL)
    parser.add_argument("--home", type=Path, required=True,
                        help="Private directory outside your home (empty for a fresh run; existing only for explicit fixture resume).")
    parser.add_argument(
        "--disposable", action="store_true",
        help="Confirm the selected driver reaches a disposable VM that this test may stop and restart.",
    )
    args = parser.parse_args()
    if not args.disposable:
        parser.error("--disposable is required because the test restarts the VM")
    home = disposable_home(args.home)
    driver = ["/usr/bin/python3", "-I", "-c", SHIM, str(home), str(args.devctl.resolve(strict=True))]
    print(f"Using disposable home {home} (guest under {home}/.devbox)", flush=True)
    dev(driver, "up", "--cpus", "4", "--memory-gib", "4", "--disk-gib", "30", timeout=1800)
    channels(driver)
    check_image_import(driver)
    print("PASS guest argv, mode, environment and redirected byte streams", flush=True)
    resource_limits(driver, 4, 4, 30)
    print("PASS guest CPU, memory and root disk limits", flush=True)
    host_loopback(driver)
    no_auto_forward(driver)
    print("PASS host loopback isolation and guest listener exposure probes", flush=True)
    rootless_container(driver)
    print("PASS rootless Podman through devctl exec", flush=True)
    compose_services(driver)
    print("PASS Compose services: published port, volume, service names and public DNS", flush=True)
    multi_platform(driver)
    print("PASS AMD64 and ARM64 build, publish and execution (Podman manifest, Docker Compose builds)", flush=True)
    # Podman API exec can leave conmon cleanup processes for up to 300 seconds.
    prepare_fixture_stop(driver, timeout=360)
    dev(driver, "stop", timeout=180)
    stopped = dev(driver, "status")
    require(b"stopped" in stopped.stdout.lower(), "Guest did not report stopped")
    require(guest(driver, "true", check=False).returncode != 0, "Stopped guest accepted exec")
    dev(driver, "resize", "--cpus", "3", "--memory-gib", "3", "--disk-gib", "34")
    require(b"stopped" in dev(driver, "status").stdout.lower(), "Resize started the guest")
    dev(driver, "up", timeout=1800)
    resource_limits(driver, 3, 3, 34)
    print("PASS stop, resize and start", flush=True)
    wait_fixture_idle(driver)
    check_maintenance_recovery(driver, home)
    print("PASS maintenance recovery", flush=True)


if __name__ == "__main__":
    main()
