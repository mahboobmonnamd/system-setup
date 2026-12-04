#!/usr/bin/env bash
# Host-side lifecycle entry point. No automatic destructive operations.
set -euo pipefail
vm=${DEV_VM:-agent}
case "${1:-status}" in
  up) limactl start --name="$vm" "$(cd "$(dirname "$0")/.." && pwd)/vm/agent.yaml" ;;
  shell) limactl shell "$vm" sudo -iu agent ;;
  status) df -h "$HOME"; limactl list ;;
  stop) limactl stop "$vm" ;;
  *) echo "usage: bash scripts/devctl.sh {up|shell|status|stop}" >&2; exit 2 ;;
esac
