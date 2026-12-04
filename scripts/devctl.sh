#!/usr/bin/env bash
# Host-only wrapper. Qualification is deliberately not an agent admission.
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
  up)
    reserve
    limactl start --name="$vm" "$root/vm/agent.yaml"
    ;;
  qualify)
    # Synthetic tests only. No real credentials or autonomous agents.
    limactl shell --workdir / "$vm" sudo -iu agent bash -c 'set -e; test "$(id -un)" = agent; ! sudo -n true; test -z "${SSH_AUTH_SOCK:-}"; test ! -S /var/run/docker.sock; findmnt'
    ;;
  shell|herdr)
    echo "Agent admission blocked: network, credentials and effective configuration qualification incomplete." >&2
    exit 1
    ;;
  status) df -h "$HOME"; limactl list ;;
  stop) limactl stop "$vm" ;;
  *) echo "usage: bash scripts/devctl.sh {up|qualify|status|stop}" >&2; exit 2 ;;
esac
