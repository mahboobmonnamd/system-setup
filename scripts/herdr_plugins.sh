#!/usr/bin/env bash
# Register the local Herdr pane-number plugin (idempotent).
# Usage: make herdr-plugins   (after make host-config or make stow)
set -euo pipefail

if ! command -v herdr >/dev/null 2>&1; then
  echo "herdr not on PATH — run: make bootstrap" >&2
  exit 1
fi

# Ctrl-a q → on-pane 1–9 badges (tmux display-panes twin). Needs kitty_graphics.
PANE_NUMBERS="${HOME}/.config/herdr/plugins/pane-numbers"
if [[ ! -f "${PANE_NUMBERS}/herdr-plugin.toml" ]]; then
  echo "herdr pane-numbers plugin missing — run: make host-config" >&2
  exit 1
fi
herdr plugin unlink system-setup.pane-numbers >/dev/null 2>&1 || true
herdr plugin link "${PANE_NUMBERS}"

echo "Herdr plugin linked. Reload keys with: Ctrl-a r"
