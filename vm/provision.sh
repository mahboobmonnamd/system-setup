#!/usr/bin/env bash
set -euo pipefail
umask 022
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

if [[ $(id -u) != 0 || $# != 1 ]]; then
  echo "Usage as root: provision.sh ROOT_PRIVATE_ASSET_DIRECTORY" >&2
  exit 2
fi

install -d -o root -g root -m 0755 /var/lib/devbox
assets=$1
if [[ $(stat -c '%u:%a' -- "$assets") != 0:700 ]]; then
  echo "Provisioning assets must be in a root-owned mode 0700 directory" >&2
  exit 2
fi

exec 9>/var/lib/devbox/provision.lock
flock 9
rm -f /var/lib/devbox/ready
export DEBIAN_FRONTEND=noninteractive
apt_options=(-o DPkg::Lock::Timeout=120 -o Acquire::Retries=3)
codex_version=0.174.0
codex_asset=codex-aarch64-unknown-linux-musl.tar.gz
codex_sha=0e9d1672dababe7ff0acdb78126d44faefaba7481805e7f1adad6f96e371275f
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT

chmod 0700 /home/devadmin

guest_hostname=$(hostname)
if [[ ! $guest_hostname =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; then
  echo "Unsupported guest hostname: $guest_hostname" >&2
  exit 1
fi
{
  printf '127.0.1.1 %s # devbox guest hostname\n' "$guest_hostname"
  awk '!/# devbox guest hostname$/' /etc/hosts
} > "$scratch/hosts"
install -m 0644 "$scratch/hosts" /etc/hosts
printf 'manage_etc_hosts: false\n' > /etc/cloud/cloud.cfg.d/99-devbox-local-hostname.cfg
getent -s files hosts "$guest_hostname" >/dev/null

install -d -m 0755 /etc/ssh/sshd_config.d
printf 'DenyUsers agent\n' > /etc/ssh/sshd_config.d/10-devbox.conf
sshd -t
sshd -T -C user=agent,host=localhost,addr=127.0.0.1 | awk '
  $1 == "denyusers" { for (i = 2; i <= NF; i++) if ($i == "agent") denied = 1 }
  END { exit !denied }
'
systemctl reload ssh.service

# Use a static resolver even on VZ, where DHCP would otherwise supply host DNS.
printf 'nameserver 1.1.1.1\nnameserver 1.0.0.1\n' > "$scratch/resolv.conf"
install -m 0644 "$scratch/resolv.conf" /etc/resolv.conf.devbox
mv -fT /etc/resolv.conf.devbox /etc/resolv.conf

if ! command -v nft >/dev/null; then
  apt-get "${apt_options[@]}" update
  apt-get "${apt_options[@]}" install -y --no-install-recommends nftables
fi
nft --check -f "$assets/nftables.conf"
install -m 0644 "$assets/nftables.conf" /etc/nftables.conf
nft -f /etc/nftables.conf
install -d /etc/systemd/system/nftables.service.d /etc/systemd/system/systemd-networkd.service.d
cat > /etc/systemd/system/nftables.service.d/devbox.conf <<'UNIT'
[Service]
# Preserve the last loaded rules if the service is stopped or fails to restart.
ExecStop=
UNIT
cat > /etc/systemd/system/systemd-networkd.service.d/devbox.conf <<'UNIT'
[Unit]
Requires=nftables.service
After=nftables.service
UNIT
systemctl daemon-reload
systemctl enable --now nftables
systemctl is-active --quiet systemd-networkd

apt-get "${apt_options[@]}" update
apt-get "${apt_options[@]}" install -y --no-install-recommends \
  apparmor-profiles bash-completion bind9-dnsutils bubblewrap build-essential ca-certificates crun curl dbus-user-session \
  fuse-overlayfs git iproute2 jq libcap2-bin openssh-client podman python3 python3-venv ripgrep \
  slirp4netns uidmap

# Load Ubuntu's narrowly attached Bubblewrap policy and retain the guest's
# global AppArmor user namespace restriction.
install -m 0644 /usr/share/apparmor/extra-profiles/bwrap-userns-restrict \
  /etc/apparmor.d/bwrap-userns-restrict
apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict
[[ $(< /proc/sys/kernel/apparmor_restrict_unprivileged_userns) == 1 ]]

# The package can enable system-wide socket activation. Keep only the
# user's daemonless Podman CLI and user-scoped units available.
systemctl mask --now podman.socket podman.service
if [[ -S /run/podman/podman.sock ]]; then
  rm -f /run/podman/podman.sock
fi

# Keep ICMP utilities from giving the agent a raw packet capability.
if [[ -f /usr/bin/ping ]]; then
  chmod u-s /usr/bin/ping
  if [[ -n $(getcap /usr/bin/ping) ]]; then
    setcap -r /usr/bin/ping
  fi
fi

# Install the published, checksum-verified standalone CLI as a root-owned file.
curl --fail --silent --show-error --location --retry 3 \
  --connect-timeout 10 --max-time 180 --proto '=https' --proto-redir '=https' \
  --output "$scratch/$codex_asset" \
  "https://github.com/openai/codex/releases/download/rust-v$codex_version/$codex_asset"
(
  cd "$scratch"
  printf '%s  %s\n' "$codex_sha" "$codex_asset" | sha256sum --check --status
  tar -xzf "$codex_asset" --no-same-owner --no-same-permissions codex-aarch64-unknown-linux-musl
)
install -o root -g root -m 0755 "$scratch/codex-aarch64-unknown-linux-musl" /usr/local/bin/codex
install -o root -g root -m 0755 "$assets/workspace.py" /usr/local/bin/guest-workspace

if ! id agent >/dev/null 2>&1; then
  useradd --create-home --user-group --shell /bin/bash agent
fi
[[ $(id -u agent) != 0 && $(id -Gn agent) == agent ]]
[[ $(getent passwd agent | cut -d: -f6) == /home/agent ]]
chmod 0700 /home/agent
passwd -l agent >/dev/null

# Persist the user's runtime directory across individual sudo invocations.
agent_uid=$(id -u agent)
agent_service="user@$agent_uid.service"
install -d "/etc/systemd/system/$agent_service.d"
cat > "/etc/systemd/system/$agent_service.d/devbox.conf" <<'UNIT'
[Unit]
Requires=nftables.service
After=nftables.service
UNIT
systemctl daemon-reload
loginctl enable-linger agent
systemctl start "$agent_service"

as_agent() {
  runuser -u agent -- env -i HOME=/home/agent USER=agent LOGNAME=agent \
    PATH=/usr/local/bin:/usr/bin:/bin XDG_RUNTIME_DIR="/run/user/$agent_uid" "$@"
}
[[ $(as_agent /usr/local/bin/codex --version) == "codex-cli $codex_version" ]]
as_agent /usr/local/bin/codex sandbox -- /usr/bin/true
as_agent /usr/local/bin/guest-workspace list >/dev/null
[[ $(as_agent podman info --format '{{.Host.Security.Rootless}}') == true ]]

cat > /etc/systemd/system/devbox-workspace-clean.service <<'UNIT'
[Unit]
Description=Clean expired finished agent build caches
ConditionPathIsDirectory=/home/agent/.local/share/agent-workspace
Requires=nftables.service
After=nftables.service

[Service]
Type=oneshot
User=agent
Group=agent
Environment=HOME=/home/agent
ExecStart=/usr/local/bin/guest-workspace clean
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=-/home/agent/.local/share/agent-workspace
PrivateTmp=true
UNIT
cat > /etc/systemd/system/devbox-workspace-clean.timer <<'UNIT'
[Unit]
Description=Clean finished agent build caches daily

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl start devbox-workspace-clean.service
systemctl enable --now devbox-workspace-clean.timer

nft -s list table inet devbox > /var/lib/devbox/firewall.nft.new
test -s /var/lib/devbox/firewall.nft.new
mv -fT /var/lib/devbox/firewall.nft.new /var/lib/devbox/firewall.nft
printf 'codex-cli %s\n' "$codex_version" > /var/lib/devbox/ready.new
mv -fT /var/lib/devbox/ready.new /var/lib/devbox/ready
