#!/usr/bin/env bash
# Host-only wrapper. A VM name represents a trust scope, not just a session.
set -euo pipefail
vm=${DEV_VM:-agent}
[[ "$vm" =~ ^[a-z][a-z0-9-]{0,40}$ ]] || { echo "Invalid VM scope" >&2; exit 2; }
root="$(cd "$(dirname "$0")/.." && pwd)"
reserve() {
  local free
  free="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
  [[ "$free" =~ ^[0-9]+$ ]] && (( free >= 150000000 )) || {
    echo "Insufficient host free space (150 GB admission floor)" >&2; exit 1;
  }
}
case "${1:-status}" in
  up) reserve; limactl start --name="$vm" "$root/vm/agent.yaml" ;;
  shell) reserve; limactl shell "$vm" sudo -iu agent ;;
  herdr) reserve; limactl shell "$vm" sudo -iu agent herdr ;;
  status) df -h "$HOME"; limactl list ;;
  stop) limactl stop "$vm" ;;
  *) echo "usage: bash scripts/devctl.sh {up|shell|herdr|status|stop}" >&2; exit 2 ;;
esac
