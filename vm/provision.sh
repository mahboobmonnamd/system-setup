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

# DPkg::Lock::Timeout covers package installation, not the APT lists lock.
# Background Ubuntu updates can own that lock immediately after boot/resume.
# Retry only genuine lock contention; never delete locks or kill their owners.
apt_update() {
  local output status attempt
  for ((attempt=1; attempt<=25; attempt++)); do
    if output=$(LC_ALL=C apt-get "${apt_options[@]}" update 2>&1); then
      printf '%s\n' "$output"
      return 0
    else
      status=$?
    fi
    printf '%s\n' "$output" >&2
    if ! grep -Eq 'Could not get lock /var/lib/apt/lists/lock|Unable to lock directory /var/lib/apt/lists/' <<< "$output"; then
      return "$status"
    fi
    if (( attempt == 25 )); then
      echo "APT lists lock remains busy after retries; retry devup when the existing update completes." >&2
      return "$status"
    fi
    echo "APT is busy; retrying in 5 seconds ($attempt/24)." >&2
    sleep 5
  done
}

# Retry only dpkg lock contention; other failures remain visible and fail closed.
# Three 120-second attempts plus two short sleeps, within the host timeout.
apt_install() {
  local output status attempt
  for ((attempt=1; attempt<=3; attempt++)); do
    if output=$(LC_ALL=C apt-get "${apt_options[@]}" install -y --no-install-recommends "$@" 2>&1); then
      printf '%s\n' "$output"
      return 0
    else
      status=$?
    fi
    if ! grep -Eq 'Unable to acquire the dpkg frontend lock|Could not get lock /var/lib/dpkg/lock(-frontend)?' <<< "$output"; then
      printf '%s\n' "$output" >&2
      return "$status"
    fi
    if (( attempt == 3 )); then
      printf '%s\n' "$output" | tail -n 8 >&2
      echo "Package manager remains busy; retry devshell after the update completes." >&2
      return "$status"
    fi
    echo "Ubuntu package manager busy; retrying installation ($attempt/3)." >&2
    sleep 5
  done
}

codex_version=0.174.0
# Canonical package, not the standalone binary. Verify the official release
# asset digest AND the independently published release checksum manifest.
codex_asset=codex-package-aarch64-unknown-linux-musl.tar.gz
claude_version=2.1.332
claude_sha=50c305fcb8912851ce774429131d94ed6f84edbe3d8d0ed7a59dade5d893acc0
starship_version=1.27.0
starship_asset=starship-aarch64-unknown-linux-musl.tar.gz
starship_sha=341f5cbf24699fa0b27ec88965ad25f862ea09e15d35a543fd6ffdff1d2aa00d
mise_version=2026.12.3
mise_sha=6bb0706a6a4b227ea8e8994b160e7ee9659ebc5c2d1105c5eb28f9300fa5cdec
uv_version=0.13.13
uv_asset=uv-aarch64-unknown-linux-gnu.tar.gz
uv_sha=0fde2c32458c8679c6abfd391a99a3c313527d777859ac2331aa9882bff0aa9e
herdr_version=0.9.5
herdr_sha=17d7536f2da50859523680ef279dffcac8e4a235f4e46fe8da6c2ec44141897c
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
# A package upgrade can leave sshd idle behind its socket, without this directory.
install -d -m 0755 /run/sshd
sshd -t
sshd -T -C user=agent,host=localhost,addr=127.0.0.1 | awk '
  $1 == "denyusers" { for (i = 2; i <= NF; i++) if ($i == "agent") denied = 1 }
  END { exit !denied }
'
systemctl try-reload-or-restart ssh.service

# Use a static resolver even on VZ, where DHCP would otherwise supply host DNS.
printf 'nameserver 1.1.1.1\nnameserver 1.0.0.1\n' > "$scratch/resolv.conf"
install -m 0644 "$scratch/resolv.conf" /etc/resolv.conf.devbox
mv -fT /etc/resolv.conf.devbox /etc/resolv.conf

if ! command -v nft >/dev/null; then
  apt_update
  apt_install nftables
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

# Podman is the only engine. Ubuntu ships the docker CLI only inside docker.io,
# which also carries a rootful daemon: mask it before it can ever start. The CLI
# and Compose (which podman compose also uses) talk to the agent's rootless
# Podman. Multi-platform images use podman build --platform ... --manifest.
systemctl mask docker.service docker.socket containerd.service

# netavark and aardvark-dns are only recommendations of Podman, but without them
# Compose services cannot reach each other by name.
apt_update
apt_install \
  aardvark-dns netavark apparmor-profiles bash-completion bind9-dnsutils bubblewrap build-essential ca-certificates catatonit crun curl \
  dbus-user-session docker.io docker-compose-v2 fuse-overlayfs gh git gnupg iproute2 jq libcap2-bin \
  openssh-client podman python3 python3-venv ripgrep slirp4netns socat uidmap \
  zsh zsh-autosuggestions zsh-syntax-highlighting fzf fd-find tree \
  zoxide bat neovim unzip file eza

# Playwright Chromium runtime dependencies for Ubuntu 24.04 ARM64.
# Source: microsoft/playwright packages/playwright-core/src/server/registry/nativeDeps.ts.
# Browser downloads stay project/user-owned; no root execution of npm scripts.
apt_install \
  libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 \
  libcairo2 libcups2t64 libdbus-1-3 libdrm2 libgbm1 libglib2.0-0t64 \
  libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 libxcomposite1 \
  libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2 \
  fonts-liberation fonts-noto-color-emoji libfontconfig1 libfreetype6

# Load Ubuntu's narrowly attached Bubblewrap policy and retain the guest's
# global AppArmor user namespace restriction.
install -m 0644 /usr/share/apparmor/extra-profiles/bwrap-userns-restrict \
  /etc/apparmor.d/bwrap-userns-restrict
apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict
[[ $(< /proc/sys/kernel/apparmor_restrict_unprivileged_userns) == 1 ]]

# Google Chrome stable ARM64: APT verifies signed metadata and package hashes.
# Trust only the published active Google primary key, scoped to its repository.
# https://www.google.com/linuxrepositories/
mkdir -m 0700 "$scratch/chrome-gnupg"
curl --fail --silent --show-error --location --retry 3 --max-time 60 \
  --proto '=https' --proto-redir '=https' \
  https://dl.google.com/linux/linux_signing_key.pub -o "$scratch/google-key.asc"
gpg --batch --homedir "$scratch/chrome-gnupg" --import "$scratch/google-key.asc"
gpg --batch --homedir "$scratch/chrome-gnupg" \
  --export EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796 > "$scratch/google-chrome.gpg"
test -s "$scratch/google-chrome.gpg"
install -D -o root -g root -m 0644 "$scratch/google-chrome.gpg" /etc/apt/keyrings/devbox-google-chrome.gpg
# Keep Google from supplying unrelated Ubuntu packages.
cat > /etc/apt/preferences.d/devbox-google-chrome <<'PREF'
Package: google-chrome-stable
Pin: origin dl.google.com
Pin-Priority: 500

Package: *
Pin: origin dl.google.com
Pin-Priority: -1
PREF
# Prevent Chrome's maintainer scripts from adding a second unscoped source.
printf 'repo_add_once="false"\nrepo_reenable_on_distupgrade="false"\n' > /etc/default/google-chrome
printf '%s\n' 'deb [arch=arm64 signed-by=/etc/apt/keyrings/devbox-google-chrome.gpg] https://dl.google.com/linux/chrome/deb/ stable main' \
  > /etc/apt/sources.list.d/devbox-google-chrome.list
apt_update
apt_install google-chrome-stable
# The Ubuntu stock Chrome profile attaches to the root-owned ELF executable.
# If absent, install the equivalent application-specific namespace allowance.
if [[ ! -f /etc/apparmor.d/chrome ]]; then
  cat > /etc/apparmor.d/chrome <<'PROFILE'
abi <abi/4.0>,
include <tunables/global>
profile chrome /opt/google/chrome/chrome flags=(unconfined) {
  userns,
}
PROFILE
fi
apparmor_parser -r /etc/apparmor.d/chrome
[[ $(< /proc/sys/kernel/apparmor_restrict_unprivileged_userns) == 1 ]]
test -x /opt/google/chrome/chrome
[[ $(stat -c '%u:%g' /opt/google/chrome/chrome) == 0:0 ]]
# Use namespace sandboxing, not a privileged setuid helper.
chmod u-s /opt/google/chrome/chrome-sandbox

# The package can enable system-wide socket activation. Keep only the
# user's daemonless Podman CLI and user-scoped units available.
systemctl mask --now podman.socket podman.service
if [[ -S /run/podman/podman.sock ]]; then
  rm -f /run/podman/podman.sock
fi

# linux/amd64 programs run through Apple's translator, shared read-only by the
# hypervisor. A guest without the share stays arm64-only.
cat > /usr/local/sbin/devbox-rosetta <<'SH'
#!/bin/sh
set -e
# Lima also mounts its translator in non-plain mode with default mount options.
if mountpoint -q /mnt/lima-rosetta; then
  test "$(findmnt -rn -M /mnt/lima-rosetta -o SOURCE,FSTYPE)" = "vz-rosetta virtiofs"
  mount -o remount,ro,nosuid,nodev /mnt/lima-rosetta
fi
share=/run/devbox-rosetta
mkdir -p -m 0755 "$share"
if ! mountpoint -q "$share" && ! mount -t virtiofs -o ro,nosuid,nodev vz-rosetta "$share"; then
  echo "No Rosetta share; linux/amd64 is unavailable."
  exit 0
fi
# Lima removes its own "rosetta" entry during non-plain startup when binfmt is off.
[ -e /proc/sys/fs/binfmt_misc/devbox-rosetta ] || printf '%s' \
  ':devbox-rosetta:M::\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\x3e\x00:\xff\xff\xff\xff\xff\xfe\xfe\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff:/run/devbox-rosetta/rosetta:OCF' \
  > /proc/sys/fs/binfmt_misc/register
SH
chmod 0755 /usr/local/sbin/devbox-rosetta
cat > /etc/systemd/system/devbox-rosetta.service <<'UNIT'
[Unit]
Description=Register Rosetta for linux/amd64 programs
# systemd-binfmt unregisters every entry when it restarts, for example after a
# package adds a binfmt.d file; PartOf runs this again after it.
After=systemd-binfmt.service
PartOf=systemd-binfmt.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/devbox-rosetta

[Install]
WantedBy=multi-user.target systemd-binfmt.service
UNIT
systemctl daemon-reload
systemctl enable devbox-rosetta.service
systemctl restart devbox-rosetta.service

# Keep ICMP utilities from giving the agent a raw packet capability.
if [[ -f /usr/bin/ping ]]; then
  chmod u-s /usr/bin/ping
  if [[ -n $(getcap /usr/bin/ping) ]]; then
    setcap -r /usr/bin/ping
  fi
fi

# Download a published release asset and refuse anything but the reviewed bytes.
# A matching root-owned install is reused so reprovisioning stays quick.
fetch_pinned() {
  local url=$1 sha=$2 output=$3 installed=$4
  if [[ -f $installed ]] && printf '%s  %s\n' "$sha" "$installed" | sha256sum --check --status; then
    install -m 0600 "$installed" "$output"
    return
  fi
  curl --fail --silent --show-error --location --retry 3 \
    --connect-timeout 10 --max-time 420 --proto '=https' --proto-redir '=https' \
    --output "$output" "$url"
  printf '%s  %s\n' "$sha" "$output" | sha256sum --check --status
}

# Install the published, checksum-verified standalone CLIs as root-owned files.
# Additional human-operated CLI tools; reviewed release bytes, no installer scripts.
install_cli_archive() {
  local name=$1 url=$2 sha=$3 asset=$4 unpack
  unpack="$scratch/$name-unpack"
  mkdir -p "$unpack"
  fetch_pinned "$url" "$sha" "$scratch/$asset" "/var/cache/devbox/$asset"
  install -D -m 0644 "$scratch/$asset" "/var/cache/devbox/$asset"
  case "$asset" in
    *.zip) unzip -q "$scratch/$asset" -d "$unpack" ;;
    *.tar.gz) tar -C "$unpack" -xzf "$scratch/$asset" --no-same-owner --no-same-permissions ;;
  esac
  local binary
  binary=$(find "$unpack" -type f -name "$name" -print -quit)
  test -n "$binary"
  install -o root -g root -m 0755 "$binary" "/usr/local/bin/$name"
  if [[ $name == yazi ]]; then
    binary=$(find "$unpack" -type f -name ya -print -quit)
    test -n "$binary"
    install -o root -g root -m 0755 "$binary" /usr/local/bin/ya
  fi
}
install_cli_archive atuin "https://github.com/atuinsh/atuin/releases/download/v18.26.0/atuin-aarch64-unknown-linux-musl.tar.gz" \
  "00869644839922675c5ab9533a4a982bc0256d62d627f84b55ead35ebba4b911" "atuin-aarch64-unknown-linux-musl.tar.gz"
install_cli_archive yazi "https://github.com/sxyazi/yazi/releases/download/v26.9.1/yazi-aarch64-unknown-linux-musl.zip" \
  "dd569daecaae914185f295634109295ccd25c1b42b02eb89a74f651970024f2e" "yazi-aarch64-unknown-linux-musl.zip"
install_cli_archive lazygit "https://github.com/jesseduffield/lazygit/releases/download/v0.67.0/lazygit_0.67.0_linux_arm64.tar.gz" \
  "9d526b51c288110f5bf5d799075ba877705d350ca19537d2b8d8a7c8e5c2b1db" "lazygit_0.67.0_linux_arm64.tar.gz"
install_cli_archive uv "https://github.com/astral-sh/uv/releases/download/$uv_version/$uv_asset" \
  "$uv_sha" "$uv_asset"
# Ubuntu names bat and fd differently; expose familiar command names without replacing standard utilities.
ln -sfn /usr/bin/batcat /usr/local/bin/bat
ln -sfn /usr/bin/fdfind /usr/local/bin/fd

fetch_pinned "https://github.com/jdx/mise/releases/download/v$mise_version/mise-v$mise_version-linux-arm64" \
  "$mise_sha" "$scratch/mise" /usr/local/bin/mise
install -o root -g root -m 0755 "$scratch/mise" /usr/local/bin/mise
fetch_pinned "https://github.com/starship/starship/releases/download/v$starship_version/$starship_asset" \
  "$starship_sha" "$scratch/$starship_asset" "/var/cache/devbox/$starship_asset"
install -D -m 0644 "$scratch/$starship_asset" "/var/cache/devbox/$starship_asset"
tar -C "$scratch" -xzf "$scratch/$starship_asset" --no-same-owner --no-same-permissions starship
install -o root -g root -m 0755 "$scratch/starship" /usr/local/bin/starship
install -D -o root -g root -m 0644 "$assets/starship.toml" /usr/local/share/devbox/starship.toml
# The version is pinned. Obtain SHA-256 from the official GitHub release
# metadata (not latest), and cross-check the published checksum manifest.
# HTTPS and digest verification are mandatory; never execute remote installers.
codex_release="https://github.com/openai/codex/releases/download/rust-v$codex_version"
curl --fail --silent --show-error --location --retry 3 --connect-timeout 10 \
  --max-time 60 --proto '=https' --proto-redir '=https' \
  "https://api.github.com/repos/openai/codex/releases/tags/rust-v$codex_version" \
  -o "$scratch/codex-release.json"
codex_sha=$(jq -er --arg asset "$codex_asset" --arg tag "rust-v$codex_version" \
  'select(.tag_name == $tag) | [.assets[] | select(.name == $asset) | .digest] |
   select(length == 1) | .[0] | select(test("^sha256:[0-9a-f]{64}$")) | sub("^sha256:"; "")' \
  "$scratch/codex-release.json")
manifest_sha=$(jq -er '[.assets[] | select(.name == "codex-package_SHA256SUMS") | .digest] |
  select(length == 1) | .[0] | select(test("^sha256:[0-9a-f]{64}$")) | sub("^sha256:"; "")' \
  "$scratch/codex-release.json")
fetch_pinned "$codex_release/codex-package_SHA256SUMS" "$manifest_sha" \
  "$scratch/codex-sums" /var/cache/devbox/codex-package_SHA256SUMS
[[ $(awk -v asset="$codex_asset" '$2 == asset {print $1}' "$scratch/codex-sums") == "$codex_sha" ]]
fetch_pinned "$codex_release/$codex_asset" "$codex_sha" \
  "$scratch/$codex_asset" "/var/cache/devbox/$codex_asset"
install -D -m 0644 "$scratch/$codex_asset" "/var/cache/devbox/$codex_asset"
mkdir -p "$scratch/codex-package"
tar -C "$scratch/codex-package" -xzf "$scratch/$codex_asset" --no-same-owner --no-same-permissions
for component in codex-package.json bin/codex bin/codex-code-mode-host codex-path/rg codex-resources/bwrap; do
  test -f "$scratch/codex-package/$component"
done
# Install full root-owned layout, preserving relative resources.
codex_dir="/usr/local/lib/devbox/codex-$codex_version"
install -d -o root -g root -m 0755 /usr/local/lib/devbox
rm -rf -- "$codex_dir"
mv "$scratch/codex-package" "$codex_dir"
chown -R root:root "$codex_dir"
chmod -R go-w "$codex_dir"
chmod 0755 "$codex_dir" "$codex_dir/bin/codex" "$codex_dir/bin/codex-code-mode-host" \
  "$codex_dir/codex-path/rg" "$codex_dir/codex-resources/bwrap"
# Let the binary resolve its real package path through the symlink.
ln -sfn "$codex_dir/bin/codex" /usr/local/bin/codex
fetch_pinned "https://downloads.claude.ai/claude-code-releases/$claude_version/linux-arm64/claude" \
  "$claude_sha" "$scratch/claude" /usr/local/bin/claude
fetch_pinned "https://github.com/herdrdev/herdr/releases/download/v$herdr_version/herdr-linux-aarch64" \
  "$herdr_sha" "$scratch/herdr" /usr/local/bin/herdr
install -o root -g root -m 0755 "$scratch/claude" /usr/local/bin/claude
install -o root -g root -m 0755 "$scratch/herdr" /usr/local/bin/herdr
install -o root -g root -m 0755 "$assets/workspace.py" /usr/local/bin/guest-workspace
ln -sfn guest-workspace /usr/local/bin/workspace
ln -sfn guest-workspace /usr/local/bin/ws
install -o root -g root -m 0755 "$assets/ai_toolkit.sh" /usr/local/bin/ai-toolkit
install -o root -g root -m 0755 "$assets/agent-capabilities.sh" /usr/local/bin/agent-capabilities
install -d -o root -g root -m 0755 /usr/local/lib/devbox
install -o root -g root -m 0644 "$assets/devmon.py" "$assets/devmon_top.py" /usr/local/lib/devbox/
# Git and gh share owner-specific in-memory caches; no token is persisted here.
install -o root -g root -m 0755 "$assets/github_credentials.py" /usr/local/bin/devbox-github
cat > /usr/local/bin/gh <<'DEVBOX_GH'
#!/bin/sh
exec /usr/local/bin/devbox-github gh "$@"
DEVBOX_GH
chmod 0755 /usr/local/bin/gh

# The pinned binary is root-owned; stop Claude Code installing its own copies.
install -d -o root -g root -m 0755 /etc/claude-code /usr/local/share/devbox
printf '{\n  "model": "opusplan",\n  "remoteControlAtStartup": true,\n  "env": {\n    "DISABLE_AUTOUPDATER": "1",\n    "DISABLE_UPDATES": "1"\n  }\n}\n' \
  > "$scratch/managed-settings.json"
install -o root -g root -m 0644 "$scratch/managed-settings.json" /etc/claude-code/managed-settings.json
install -o root -g root -m 0644 "$assets/herdr.toml" /usr/local/share/devbox/herdr.toml
install -d -o root -g root -m 0755 /usr/local/share/devbox/agents
install -o root -g root -m 0644 "$assets/install.py" "$assets/instructions.md" \
  "$assets"/claude-*.md "$assets"/codex-*.toml /usr/local/share/devbox/agents/

if ! id agent >/dev/null 2>&1; then
  useradd --create-home --user-group --shell /usr/bin/zsh agent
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
# Only a host-selected mode asset can authorize shared source storage.
if [[ -f "$assets/workspace-mode" ]]; then
  [[ $(cat "$assets/workspace-mode") == shared ]]
  expected_tag=$(cat "$assets/shared-mount-tag")
  [[ $expected_tag =~ ^lima-[0-9a-f]{16}$ ]]
  [[ $(findmnt -rn -M /mnt/devbox-shared -o SOURCE,FSTYPE) == "$expected_tag virtiofs" ]]
  mount_options=$(findmnt -rn -M /mnt/devbox-shared -o OPTIONS)
  grep -Eq '(^|,)rw(,|$)' <<< "$mount_options" || exit 1
  # The quoted script must expand paths in the guest agent shell, not as root.
  # shellcheck disable=SC2016
  as_agent /bin/bash -ec '
    umask 077
    path=/mnt/devbox-shared/.devbox-workspaces
    mkdir -p -- "$path"
    test -d "$path" && test ! -L "$path"
    for directory in /mnt/devbox-shared "$path"; do
      probe=$(mktemp "$directory/.write-probe.XXXXXXXX")
      trap "rm -f -- \"$probe\" \"$probe.renamed\"" EXIT
      printf test > "$probe"
      test "$(cat "$probe")" = test
      mv -- "$probe" "$probe.renamed"
      rm -- "$probe.renamed"
      trap - EXIT
    done
    mkdir -p ~/.local/share/agent-workspace-cache ~/.local/share/agent-workspace-locks
    if test -L ~/Developer; then
      test "$(readlink ~/Developer)" = /mnt/devbox-shared
    elif test ! -e ~/Developer; then
      ln -s /mnt/devbox-shared ~/Developer
    else
      echo "Existing Developer directory: refusing to hide or move source" >&2
      exit 1
    fi
  '
  install -o root -g root -m 0644 "$assets/shared-mount-tag" /var/lib/devbox/shared-mount-tag
  install -o root -g root -m 0644 "$assets/workspace-mode" /var/lib/devbox/workspace-mode
else
  test ! -e /var/lib/devbox/workspace-mode
  test ! -e /var/lib/devbox/shared-mount-tag
fi
# Common dotfiles are root-owned reviewed assets, not a mount of the Mac home.
install -d -o root -g root -m 0755 /usr/local/share/devbox/dotfiles
for name in common.gitconfig zshrc exports.zsh plugins.zsh aliases.zsh functions.zsh fzf.zsh atuin.toml nvim-guest.lua; do
  install -o root -g root -m 0644 "$assets/$name" "/usr/local/share/devbox/dotfiles/$name"
done
# Keep user-owned files; only seed missing links and a marked source line.
# Run all home-directory changes as the unprivileged account.
as_agent /usr/bin/python3 -I - <<'DEVBOX_DOTFILES'
from pathlib import Path
import os
import subprocess
import tempfile

home = Path.home()
source = Path("/usr/local/share/devbox/dotfiles")
config = home / ".config/zsh"
config.mkdir(parents=True, exist_ok=True)
for name in ("exports.zsh", "plugins.zsh", "aliases.zsh", "functions.zsh", "fzf.zsh"):
    target = config / name
    if not os.path.lexists(target):
        target.symlink_to(source / name)
    elif not target.is_symlink() or target.readlink() != source / name:
        print(f"Kept existing {target}")

nvim = home / ".config/nvim"
nvim.mkdir(parents=True, exist_ok=True)
if not os.path.lexists(nvim / "init.lua") and not os.path.lexists(nvim / "init.vim"):
    (nvim / "init.lua").symlink_to(source / "nvim-guest.lua")

atuin = home / ".config/atuin"
atuin.mkdir(parents=True, exist_ok=True)
if not os.path.lexists(atuin / "config.toml"):
    (atuin / "config.toml").symlink_to(source / "atuin.toml")

rc = home / ".zshrc"
line = 'source /usr/local/share/devbox/dotfiles/zshrc # system-setup shared shell'
if rc.is_symlink():
    print("Kept existing .zshrc symlink; add shared source manually if needed.")
else:
    previous = rc.read_text() if rc.exists() else ""
    if line not in previous.splitlines():
        mode = rc.stat().st_mode & 0o777 if rc.exists() else 0o600
        fd, temporary = tempfile.mkstemp(prefix=".zshrc.", dir=home)
        try:
            with os.fdopen(fd, "w") as out:
                out.write(line + "\n" + previous)
            os.chmod(temporary, mode)
            os.replace(temporary, rc)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

shared = str(source / "common.gitconfig")
result = subprocess.run(["/usr/bin/git", "config", "--global", "--get-all", "include.path"],
                        capture_output=True, text=True)
if result.returncode not in (0, 1):
    raise RuntimeError("Cannot read existing Git configuration")
if shared not in result.stdout.splitlines():
    subprocess.run(["/usr/bin/git", "config", "--global", "--add", "include.path", shared], check=True)
DEVBOX_DOTFILES
# Lima-only Codex system default. Codex 0.174.0 loads /etc/codex/config.toml
# below user, project and session overrides. Do not edit the agent's config.toml
# or the native Mac template. The root-owned guest firewall remains authoritative.
install -d -o root -g root -m 0755 /etc/codex
cat > "$scratch/codex-system.toml" <<'DEVBOX_CODEX_SYSTEM'
# Managed by system-setup: Lima guest default only.
[sandbox_workspace_write]
network_access = true
DEVBOX_CODEX_SYSTEM
if [[ -e /etc/codex/config.toml || -L /etc/codex/config.toml ]]; then
  if [[ -L /etc/codex/config.toml || ! -f /etc/codex/config.toml ]] || \
      ! cmp -s "$scratch/codex-system.toml" /etc/codex/config.toml; then
    echo "Existing guest /etc/codex/config.toml differs; reconcile it before provisioning. Kept it unchanged." >&2
    exit 1
  fi
fi
install -o root -g root -m 0644 "$scratch/codex-system.toml" /etc/codex/config.toml

# Codex 0.174.0 persists remote-control preference in daemon settings, not config.toml.
# Seed only an absent preference; preserve explicit user opt-outs and updater settings.
# Do not start/restart the daemon or pair devices during provisioning.
as_agent /usr/bin/python3 -I - <<'DEVBOX_CODEX_REMOTE'
import json
import os
from pathlib import Path
import tempfile

path = Path.home() / ".codex/app-server-daemon/settings.json"
try:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("settings file is a symlink")
    settings = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(settings, dict):
        raise ValueError("settings must be a JSON object")
    if "remoteControlEnabled" not in settings:
        settings["remoteControlEnabled"] = True
        fd, temporary = tempfile.mkstemp(prefix=".settings.", dir=path.parent)
        try:
            with os.fdopen(fd, "w") as out:
                json.dump(settings, out, indent=2)
                out.write("\n")
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
except (OSError, ValueError) as error:
    print(f"Kept Codex remote-control settings unchanged: {error}")
DEVBOX_CODEX_REMOTE
# Also use Zsh for new Herdr panes and login shells.
usermod -s /usr/bin/zsh agent
as_agent /usr/local/bin/mise --version >/dev/null
[[ $(as_agent /usr/local/bin/uv --version) == "uv $uv_version"* ]]
# Optional free tools: installation is user-owned, during the existing idle
# provisioning gate only. A package outage must not make the development VM unusable.
# MCP registration and indexing remain explicit user choices.
package=serena-agent==2.1.0
# shellcheck disable=SC2016
as_agent /bin/bash -c 'cd "$HOME" && exec /usr/bin/timeout --kill-after=15s 180s /usr/local/bin/uv tool install --python /usr/bin/python3 "$1"' toolkit "$package" ||
  echo "warning: optional toolkit install failed ($package); retry when idle" >&2
as_agent /usr/local/bin/starship --version >/dev/null
for tool in atuin zoxide yazi ya lazygit nvim bat eza; do
  as_agent "$tool" --version >/dev/null
done
for name in zshrc exports.zsh plugins.zsh aliases.zsh functions.zsh fzf.zsh; do
  as_agent /usr/bin/zsh -n "/usr/local/share/devbox/dotfiles/$name"
done
# Docker clients talk to the agent's own rootless Podman through a user socket.
as_agent systemctl --user enable --now podman.socket
# shellcheck disable=SC2016
as_agent bash -ec 'docker context inspect devbox >/dev/null 2>&1 || {
  docker context create devbox --docker "host=unix://$XDG_RUNTIME_DIR/podman/podman.sock" >/dev/null
  docker context use devbox >/dev/null
}' || echo "warning: could not set the agent's Docker context" >&2
# Seed the multiplexer keys once, writing as the agent inside its own home.
# shellcheck disable=SC2016
as_agent bash -ec 'if [[ ! -e $HOME/.config/herdr/config.toml ]]; then
  install -d -m 0700 "$HOME/.config" "$HOME/.config/herdr"
  install -m 0600 /usr/local/share/devbox/herdr.toml "$HOME/.config/herdr/config.toml"
fi'
# Shared agent instructions, written as the agent so nothing runs as root inside its home.
as_agent /usr/bin/python3 -I /usr/local/share/devbox/agents/install.py >/dev/null ||
  echo "warning: could not install the shared agent instructions" >&2
# Offer the status line that records Claude limits for ws top, once, as the agent.
as_agent /usr/bin/python3 -I /usr/local/lib/devbox/devmon.py configure-statusline \
  --once --command '/usr/local/bin/ws statusline' >/dev/null ||
  echo "warning: could not configure the Claude Code status line" >&2
[[ $(as_agent /usr/local/bin/codex --version) == "codex-cli $codex_version" ]]
[[ $(as_agent /usr/local/bin/claude --version) == "$claude_version (Claude Code)" ]]
[[ $(as_agent /usr/local/bin/herdr --version) == "herdr $herdr_version" ]]
printf '%s (Claude Code)\n' "$claude_version" > /var/lib/devbox/claude.version
# Probe with an empty Codex home so agent-edited settings cannot block provisioning.
probe_home=$(as_agent mktemp -d -p /home/agent .codex-probe.XXXXXXXX)
as_agent CODEX_HOME="$probe_home" /usr/local/bin/codex sandbox -- /usr/bin/true
as_agent rm -rf -- "$probe_home"
as_agent /usr/local/bin/guest-workspace list >/dev/null
# Agent-edited container settings must not lock the operator out; qualify checks this strictly.
[[ $(as_agent podman info --format '{{.Host.Security.Rootless}}') == true ]] ||
  echo "warning: rootless Podman check failed" >&2

cleanup_condition="ConditionPathIsDirectory=/home/agent/.local/share/agent-workspace"
if [[ -f /var/lib/devbox/workspace-mode ]]; then
  cleanup_condition="ConditionPathIsDirectory=/mnt/devbox-shared/.devbox-workspaces"
fi
cat > /etc/systemd/system/devbox-workspace-clean.service <<UNIT
[Unit]
Description=Clean expired finished agent build caches
$cleanup_condition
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
# /tmp holds the short temporary directories of long-named tasks.
ReadWritePaths=-/home/agent/.local/share/agent-workspace -/home/agent/.local/share/agent-workspace-cache -/home/agent/.local/share/agent-workspace-locks -/mnt/devbox-shared/.devbox-workspaces /tmp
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
# Only dangling images older than a week: tagged images and volumes may be wanted.
cat > /etc/systemd/system/devbox-image-prune.service <<UNIT
[Unit]
Description=Prune old dangling agent container images
Requires=nftables.service $agent_service
After=nftables.service $agent_service

[Service]
Type=oneshot
User=agent
Group=agent
Environment=HOME=/home/agent
Environment=XDG_RUNTIME_DIR=/run/user/$agent_uid
ExecStart=/usr/bin/flock --shared --nonblock --conflict-exit-code 75 /var/lib/devbox /usr/bin/podman image prune --force --filter until=168h
SuccessExitStatus=75
UNIT
cat > /etc/systemd/system/devbox-image-prune.timer <<'UNIT'
[Unit]
Description=Prune old dangling agent container images weekly

[Timer]
OnCalendar=weekly
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload

nft -s list table inet devbox > /var/lib/devbox/firewall.nft.new
test -s /var/lib/devbox/firewall.nft.new
mv -fT /var/lib/devbox/firewall.nft.new /var/lib/devbox/firewall.nft
# Background cleanup must not run inside provisioning's maintenance gate.
systemctl enable --now devbox-workspace-clean.timer devbox-image-prune.timer
printf 'codex-cli %s\n' "$codex_version" > /var/lib/devbox/ready.new
mv -fT /var/lib/devbox/ready.new /var/lib/devbox/ready
