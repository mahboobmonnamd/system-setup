#!/usr/bin/env bash
set -euo pipefail
umask 022
[[ $(id -u) == 0 ]] || exit 1
export DEBIAN_FRONTEND=noninteractive
# This guest has no host mounts, no agent credentials, and is disposable until admitted.
apt-get -o Acquire::Retries=3 update
apt-get -o DPkg::Lock::Timeout=120 install -y --no-install-recommends \
  nftables git ca-certificates curl xz-utils build-essential pkg-config libssl-dev \
  python3 util-linux gh bubblewrap
chmod 0700 /home/pcadmin
if ! id paperclip >/dev/null 2>&1; then
  useradd --create-home --shell /bin/bash --user-group paperclip
fi
chmod 0700 /home/paperclip
passwd -l paperclip
[[ $(id -Gn paperclip) == paperclip ]]
install -d -m 0755 /etc/ssh/sshd_config.d /run/sshd
printf 'DenyUsers paperclip\n' >/etc/ssh/sshd_config.d/10-paperclip.conf
sshd -t
systemctl try-reload-or-restart ssh.service
# The host appends the reviewed firewall to this script through a quoted here-doc.
