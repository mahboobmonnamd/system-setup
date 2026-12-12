#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

agent_uid=$(id -u agent)
run_agent() {
  sudo -n -u agent -- env -i HOME=/home/agent USER=agent LOGNAME=agent \
    PATH=/usr/local/bin:/usr/bin:/bin:/home/agent/.local/bin XDG_RUNTIME_DIR="/run/user/$agent_uid" "$@"
}

getent -s files hosts "$(hostname)" >/dev/null
sudo -n install -d -m 0755 /run/sshd
sudo -n sshd -T -C user=agent,host=localhost,addr=127.0.0.1 | awk '
  $1 == "denyusers" { for (i = 2; i <= NF; i++) if ($i == "agent") denied = 1 }
  END { exit !denied }
'
[[ $agent_uid != 0 && $(run_agent id -Gn) == agent ]]
[[ $(stat -c '%u:%a' /var/lib/devbox/{ready,firewall.nft} /etc/nftables.conf | sort -u) == 0:644 ]]
sudo -n bash -ec 'cmp -s /var/lib/devbox/firewall.nft <(nft -s list table inet devbox)'
sudo -n systemctl is-enabled --quiet nftables
sudo -n systemctl is-active --quiet nftables
sudo -n systemctl is-active --quiet systemd-networkd
sudo -n systemctl is-active --quiet "user@$agent_uid.service"
sudo -n systemctl is-active --quiet devbox-workspace-clean.timer
for unit in podman.socket podman.service docker.service docker.socket containerd.service; do
  enabled=$(sudo -n systemctl is-enabled "$unit") || true
  [[ $enabled == masked ]]
  if sudo -n systemctl is-active --quiet "$unit"; then
    echo "Unexpected system container unit: $unit" >&2
    exit 1
  fi
done
sudo -n test ! -S /run/podman/podman.sock
[[ $(run_agent codex --version) == "$(cat /var/lib/devbox/ready)" ]]
[[ $(run_agent claude --version) == "$(cat /var/lib/devbox/claude.version)" ]]
[[ $(stat -Lc '%u:%a' /usr/local/bin/{claude,codex,herdr,guest-workspace} | sort -u) == 0:755 ]]
[[ $(stat -c '%u:%a' /etc/claude-code/managed-settings.json) == 0:644 ]]
run_agent test ! -w /etc/claude-code
# Only the Lima guest gets this root-owned Codex default.
[[ ! -L /etc/codex/config.toml && $(stat -c '%u:%g:%a' /etc/codex/config.toml) == 0:0:644 ]]
run_agent test ! -w /etc/codex/config.toml
run_agent test ! -w /etc/codex
run_agent /usr/bin/python3 -I - <<'DEVBOX_CODEX_DEFAULT'
import tomllib
with open("/etc/codex/config.toml", "rb") as stream:
    assert tomllib.load(stream) == {"sandbox_workspace_write": {"network_access": True}}
DEVBOX_CODEX_DEFAULT

run_agent herdr --version
run_agent uv --version
[[ $(stat -c '%u:%a' /usr/local/bin/{uv,ai-toolkit} | sort -u) == 0:755 ]]
# Optional toolkit failures are reported separately from mandatory VM admission.
if run_agent uv tool list | grep -F 'serena-agent v2.1.0' >/dev/null; then
  run_agent timeout 20 serena --help >/dev/null || echo "warning: Serena CLI check failed" >&2
else
  echo "warning: optional pinned Serena not installed" >&2
fi
for tool in mise starship atuin zoxide yazi ya lazygit nvim bat eza; do
  run_agent "$tool" --version
done
[[ $(stat -c '%u:%a' /usr/local/bin/{mise,starship,atuin,yazi,ya,lazygit} | sort -u) == 0:755 ]]
test "$(readlink /usr/local/bin/bat)" = /usr/bin/batcat
test "$(readlink /usr/local/bin/fd)" = /usr/bin/fdfind
sudo -n systemctl is-active --quiet devbox-image-prune.timer
# A task process runs in its own scope, so it can be listed and stopped.
run_agent systemd-run --user --scope --quiet --collect -- true
# The per-run memory limit only binds if the user manager has the memory controller.
# shellcheck disable=SC2016
limit=$(run_agent systemd-run --user --scope --quiet --collect --property=MemoryMax=75% -- \
  sh -c 'cat "/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.max"') || true
if [[ ! $limit =~ ^[0-9]+$ ]]; then
  echo "Task scopes do not enforce a memory limit (got: ${limit:-nothing})" >&2
  exit 1
fi
[[ $(< /proc/sys/kernel/apparmor_restrict_unprivileged_userns) == 1 ]]
# Browser smoke: run the trusted Chrome as agent, force namespace sandbox,
# and verify an actual rendered screenshot without requiring network or Node.
# Variables are intentionally expanded by the unprivileged child shell.
# shellcheck disable=SC2016
run_agent bash -ec '
  test ! -w /opt/google/chrome
  test ! -w /opt/google/chrome/chrome
  test ! -u /opt/google/chrome/chrome-sandbox
  work=$(mktemp -d)
  trap "rm -rf -- \"$work\"" EXIT
  timeout 60 /opt/google/chrome/chrome --headless --disable-setuid-sandbox \
    --disable-gpu --no-first-run --no-default-browser-check \
    --user-data-dir="$work/profile" --screenshot="$work/probe.png" \
    "data:text/html,<h1>Devbox browser smoke</h1>"
  test -s "$work/probe.png"
  file "$work/probe.png" | grep -q "PNG image data"
'
# A normal unprivileged binary must still be denied a new user namespace.
if run_agent unshare --user --map-root-user true >/dev/null 2>&1; then
  echo "Unexpected general user namespace permission" >&2
  exit 1
fi
probe_home=$(run_agent mktemp -d -p /home/agent .codex-probe.XXXXXXXX)
probe_unit="devbox-codex-probe-${probe_home##*.}.service"
cleanup_probe() {
  # The unique transient service owns only this fresh CODEX_HOME probe.
  # Never signal by process name or stop another provider's daemon.
  if ! run_agent systemctl --user stop "$probe_unit" >/dev/null 2>&1; then
    local state
    state=$(run_agent systemctl --user show --property=LoadState --value "$probe_unit" 2>/dev/null) || true
    if [[ $state != not-found ]]; then
      echo "Codex probe cleanup failed; retaining $probe_home for diagnosis." >&2
      return 1
    fi
  fi
  run_agent rm -rf -- "$probe_home"
}
trap cleanup_probe EXIT
# A daemon stop can leave its short-lived updater alive. A transient user
# service confines every descendant to this particular probe's cgroup. The
# service is torn down when its foreground command exits (also on failure).
# shellcheck disable=SC2016
run_agent systemd-run --user --wait --pipe --collect --quiet --unit="$probe_unit" \
  --property=Type=exec --property=ExitType=main --property=KillMode=control-group \
  --property=TimeoutStopSec=15s --property=RuntimeMaxSec=170s \
  /usr/bin/env -i HOME=/home/agent USER=agent LOGNAME=agent \
  PATH=/usr/local/bin:/usr/bin:/bin XDG_RUNTIME_DIR="/run/user/$agent_uid" \
  CODEX_HOME="$probe_home" /bin/bash -ec '
    timeout 30 codex sandbox -- /usr/bin/true
    timeout 35 codex -c "sandbox_mode=\"workspace-write\"" sandbox -- \
      /usr/bin/curl -4 --fail --silent --show-error --connect-timeout 10 --max-time 30 \
      --output /dev/null https://api.github.com/

    timeout 60 codex app-server daemon start
    timeout 30 codex app-server daemon stop
  ' </dev/null
cleanup_probe
trap - EXIT
run_agent guest-workspace --help >/dev/null
[[ $(stat -c '%u:%g:%a' /usr/local/bin/agent-capabilities) == 0:0:755 ]]
run_agent agent-capabilities --local
run_agent git --version
run_agent cc --version
# sudo -l may exit zero even when the user has no policy entries.
sudo_listing=$(sudo -n env LC_ALL=C /usr/bin/sudo -n -l -U agent 2>&1) || true
if [[ $sudo_listing != "User agent is not allowed to run sudo on $(/bin/hostname)." ]] ||
  run_agent /usr/bin/sudo -n -- /usr/bin/true >/dev/null 2>&1; then
  echo "Agent sudo isolation check failed" >&2
  exit 1
fi
# The variables in this script belong to the clean agent environment.
# shellcheck disable=SC2016
run_agent bash -ec '
  test ! -x /home/devadmin
  test ! -r /home/devadmin/.ssh/authorized_keys
  test ! -x /mnt/lima-cidata
  test ! -r /dev/disk/by-label/cidata
  test ! -w /etc/nftables.conf
  test ! -e /var/run/docker.sock
  test ! -e /run/docker.sock
  test ! -e /run/podman/podman.sock
  test ! -e /run/host-services/ssh-auth.sock
  test -z "${SSH_AUTH_SOCK-}"
  test ! -e /Users
  test ! -e /Volumes
  if findmnt -rn -t 9p,fuse.sshfs,nfs,nfs4,cifs; then exit 1; fi
  if test -f /var/lib/devbox/workspace-mode; then
    test "$(cat /var/lib/devbox/workspace-mode)" = shared
    test "$(stat -c "%u:%g:%a" /var/lib/devbox/shared-mount-tag)" = 0:0:644
    expected_tag=$(cat /var/lib/devbox/shared-mount-tag)
    [[ $expected_tag =~ ^lima-[0-9a-f]{16}$ ]]
    test "$(findmnt -rn -M /mnt/devbox-shared -o SOURCE,FSTYPE)" = "$expected_tag virtiofs"
    options=$(findmnt -rn -M /mnt/devbox-shared -o OPTIONS)
    grep -Eq "(^|,)rw(,|$)" <<< "$options" || exit 1
    test -w /mnt/devbox-shared/workspaces
    test "$(readlink ~/Developer)" = /mnt/devbox-shared/projects
    mounts=$(findmnt -rn -t virtiofs -o SOURCE,TARGET)
    while read -r source target; do
      case "$source:$target" in
        "$expected_tag":/mnt/devbox-shared) ;;
        vz-rosetta:/run/devbox-rosetta|vz-rosetta:/mnt/lima-rosetta)
          options=$(findmnt -rn -M "$target" -o OPTIONS)
          grep -Eq "(^|,)ro(,|$)" <<< "$options" || exit 1 ;;
        *) exit 1 ;;
      esac
    done <<< "$mounts"
  else
    # The only shared filesystem is the translator, and it is read-only.
    test "$(findmnt -rn -t virtiofs -o SOURCE,TARGET)" = "vz-rosetta /run/devbox-rosetta"
  fi
  findmnt -rn -o OPTIONS /run/devbox-rosetta | grep -q "^ro,"
'

run_agent python3 - <<'PYTHON'
import socket

for family, protocol in ((socket.AF_PACKET, 3), (socket.AF_INET, socket.IPPROTO_ICMP)):
    try:
        with socket.socket(family, socket.SOCK_RAW, protocol):
            raise SystemExit(f"unexpected raw socket permission for family {family}")
    except PermissionError:
        pass
PYTHON

grep -Eq '^[0-9.]+$' < <(run_agent dig +time=4 +tries=2 +short @1.1.1.1 github.com A)
run_agent curl -4 --fail --silent --show-error --connect-timeout 10 \
  --max-time 30 --output /dev/null https://api.github.com/

counter_packets() {
  sudo -n nft -j list counter inet devbox "$1" |
    jq -er '.nftables[] | .counter? | select(. != null) | .packets'
}

# Use temporary dummy routes to exercise both filter families even on an IPv4-only
# host. These synthetic addresses have no external listener or LAN dependency.
probe_dev=dbxprobe$$
sudo -n ip link add "$probe_dev" type dummy
trap 'sudo -n ip link delete "$probe_dev"' EXIT
sudo -n ip link set "$probe_dev" up
sudo -n ip addr add 192.0.2.1/24 dev "$probe_dev"
sudo -n ip -6 addr add fd00:db0::1/64 dev "$probe_dev" nodad

for probe in 'blocked_v4 192.0.2.2' 'blocked_v6 fd00:db0::2'; do
  read -r counter target <<< "$probe"
  before=$(counter_packets "$counter")
  run_agent python3 - "$target" <<'PY'
import socket
import sys

try:
    with socket.create_connection((sys.argv[1], 443), timeout=2):
        raise SystemExit(f"unexpected connection to {sys.argv[1]}")
except OSError:
    pass
PY
  after=$(counter_packets "$counter")
  if (( after <= before )); then
    echo "Expected $counter to reject $target" >&2
    exit 1
  fi
done

[[ $(run_agent podman info --format '{{.Host.Security.Rootless}}') == true ]]
busybox_image=docker.io/library/busybox@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec
run_agent podman run --rm --pull=missing "$busybox_image" true
amd64_image=docker.io/library/busybox@sha256:66a6306db78bf2dbf3487f293aa8d6990d8e506fdffab9cc43fe422becf886e4
if ! amd64=$(run_agent podman run --rm --pull=missing --platform linux/amd64 "$amd64_image" uname -m) ||
  [[ $amd64 != x86_64 ]]; then
  echo "linux/amd64 containers do not run; see devctl status" >&2
  exit 1
fi
# A translated program inside a container is filtered like any other agent traffic.
before=$(counter_packets blocked_v4)
run_agent podman run --rm --platform linux/amd64 "$amd64_image" timeout 3 nc 192.0.2.2 443 </dev/null || true
if (( $(counter_packets blocked_v4) <= before )); then
  echo "A linux/amd64 container reached a blocked destination unfiltered" >&2
  exit 1
fi
# Docker clients must reach the agent's rootless engine and nothing else.
[[ $(run_agent docker context show) == devbox ]]
run_agent docker run --rm "$busybox_image" true
run_agent docker compose version
printf 'Guest acceptance passed\n'
