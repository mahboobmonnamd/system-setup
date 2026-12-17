#!/usr/bin/env bash
# Dedicated opt-in Paperclip guest; never touches devctl or the default Lima home.
set -euo pipefail
umask 077
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
die() { echo "$*" >&2; exit 1; }
usage() { echo 'Usage: bash scripts/paperclip-vm.sh create|start|stop|status|check|install|shell|serve|tunnel'; }
[[ $# == 1 ]] || { usage; exit 2; }
case "$1" in
  create|start|stop|status|check|install|shell|serve|tunnel) ;;
  *) usage; exit 2;;
esac
[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] || die 'Apple Silicon macOS required.'
[[ $(id -u) != 0 ]] || die 'Run as the Mac owner, not root.'
export LIMA_HOME="$HOME/.paperclip-lima"
lima=/opt/homebrew/bin/limactl
[[ -x $lima ]] || die 'Install Lima first with make vm.'
[[ ! -L $LIMA_HOME ]] || die 'Refusing symlink Lima home.'
instance=$LIMA_HOME/paperclip
template=$root/vm/paperclip.yaml
firewall=$root/vm/paperclip.nft
digest() { shasum -a 256 "$1" | awk '{print $1}'; }
guard() {
  # Apple's free-memory indicator is heuristic, not a measurement of actual pressure.
  local percent free_kib
  percent=$(memory_pressure -Q | awk '/System-wide memory free percentage:/ {gsub(/%/,"",$5); print $5}')
  [[ $percent =~ ^[0-9]+$ && $percent -ge 30 ]] || die 'Insufficient/unavailable host memory headroom. Defer until household load is low.'
  free_kib=$(df -Pk "$HOME" | awk 'NR==2 {print $4}')
  [[ $free_kib =~ ^[0-9]+$ && $free_kib -ge 20971520 ]] || die 'Keep at least 20 GiB physical disk headroom.'
}
owned() {
  [[ -d $instance && ! -L $instance && -f $instance/.paperclip-template && ! -L $instance/.paperclip-template ]] || die 'No managed Paperclip guest; refusing to touch an unknown instance.'
  [[ $(cat "$instance/.paperclip-template") == "$(digest "$template")" ]] || die 'Template changed; review and migrate explicitly, never recreate in place.'
  [[ $(cat "$instance/.paperclip-config") == "$(digest "$instance/lima.yaml")" ]] || die 'Lima configuration changed; inspect before proceeding.'
}
guest() { "$lima" shell --workdir /tmp paperclip "$@"; }
admin() { guest sudo -n -- "$@"; }
check() {
  admin bash -s -- "$(digest "$firewall")" <<'CHECK'
set -euo pipefail
[[ $(sha256sum /etc/nftables.conf | awk '{print $1}') == "$1" ]]
systemctl is-active --quiet nftables
systemctl is-enabled --quiet nftables
[[ $(stat -c "%u:%a" /var/lib/paperclip-firewall) == 0:644 ]]
nft -s list table inet paperclip | cmp -s /var/lib/paperclip-firewall -
[[ $(id -Gn paperclip) == paperclip ]]
if sudo -n -u paperclip sudo -n true 2>/dev/null; then exit 1; fi
[[ $(passwd -S paperclip | awk '{print $2}') == L ]]
[[ $(nproc) == 2 ]]
[[ ! -e /Users && ! -e /Volumes ]]
if findmnt -rn -t virtiofs,9p,fuse.sshfs,nfs,nfs4,cifs | grep -q .; then exit 1; fi
mkdir -p -m 0755 /run/sshd
sshd -T -C user=paperclip,host=localhost,addr=127.0.0.1 | grep -Eq '^denyusers.*paperclip'
echo 'Guest admission checks passed (live household/network probes still required).'
CHECK
}
runner() {
  guest sudo -n -H -u paperclip -- env -i HOME=/home/paperclip USER=paperclip LOGNAME=paperclip TERM="${TERM:-dumb}" \
    PATH=/home/paperclip/.local/bin:/home/paperclip/.local/node/bin:/home/paperclip/.local/npm/bin:/home/paperclip/.cargo/bin:/usr/local/bin:/usr/bin:/bin \
    CARGO_BUILD_JOBS=2 RUST_TEST_THREADS=2 "$@"
}
case "$1" in
  create)
    [[ ! -e $instance ]] || die 'Instance exists; no replacement.'
    guard
    mkdir -p "$LIMA_HOME"
    chmod 0700 "$LIMA_HOME"
    "$lima" create --tty=false --name=paperclip "$template"
    digest "$template" > "$instance/.paperclip-template"
    digest "$instance/lima.yaml" > "$instance/.paperclip-config"
    ;;
  start)
    owned; guard
    "$lima" start --tty=false paperclip
    # First provisioning only; on later boots fail closed rather than rewriting firewall.
    if ! admin test -f /var/lib/paperclip-firewall; then
      {
        cat "$root/vm/paperclip-provision.sh"
        printf "\ncat > /etc/nftables.conf <<'PAPERCLIP_NFT'\n"
        cat "$firewall"
        printf "\nPAPERCLIP_NFT\n"
        cat <<'PROVISION'
nft --check -f /etc/nftables.conf
nft -f /etc/nftables.conf
install -d /etc/systemd/system/nftables.service.d /etc/systemd/system/systemd-networkd.service.d
printf '[Service]\nExecStop=\n' >/etc/systemd/system/nftables.service.d/paperclip.conf
printf '[Unit]\nRequires=nftables.service\nAfter=nftables.service\n' >/etc/systemd/system/systemd-networkd.service.d/paperclip.conf
systemctl daemon-reload
systemctl enable --now nftables
# Static DNS: do not use the host DNS proxy inside this guest.
printf 'nameserver 1.1.1.1\nnameserver 1.0.0.1\n' >/etc/resolv.conf.paperclip
mv -fT /etc/resolv.conf.paperclip /etc/resolv.conf
nft -s list table inet paperclip > /var/lib/paperclip-firewall
chmod 0644 /var/lib/paperclip-firewall
PROVISION
      } | admin bash -s
    fi
    check
    ;;
  stop) owned; "$lima" stop paperclip ;; # only after owner has drained tasks/server
  status) owned; "$lima" list paperclip; memory_pressure -Q; sysctl vm.swapusage ;;
  check) owned; check ;;
  install) owned; guard; check; runner bash -s < "$root/vm/paperclip-install.sh" ;;
  shell)
    owned; check
    # HOME is the guest user home, not the host.
    # shellcheck disable=SC2016
    runner bash -c 'cd "$HOME"; exec bash --noprofile --norc -i' ;;
  serve)
    owned; guard; check
    # Guest variables deliberately expanded there.
    # shellcheck disable=SC2016
    runner bash -c 'cd "$HOME"; test -f "$HOME/.paperclip/instances/default/config.json" || { echo "Onboard manually first" >&2; exit 1; }; exec /usr/bin/flock -n -E 75 "$HOME/.local/state/paperclip-server.lock" env PAPERCLIP_DEPLOYMENT_MODE=authenticated PAPERCLIP_DEPLOYMENT_EXPOSURE=private PAPERCLIP_BIND=loopback PORT=3100 HEARTBEAT_SCHEDULER_ENABLED=false PAPERCLIP_UPDATE_CHECK=0 paperclipai run --no-repair --config "$HOME/.paperclip/instances/default/config.json"'
    ;;
  tunnel)
    owned; check
    cfg=$(mktemp)
    trap 'rm -f -- "$cfg"' EXIT
    "$lima" show-ssh --format=config paperclip > "$cfg"
    /usr/bin/ssh -F "$cfg" -o ClearAllForwardings=no -o ExitOnForwardFailure=yes -o ForwardAgent=no -o ControlMaster=no -o ControlPath=none -N -L 127.0.0.1:13100:127.0.0.1:3100 lima-paperclip
    ;;
esac
