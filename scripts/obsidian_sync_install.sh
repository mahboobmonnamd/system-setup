#!/usr/bin/env bash
# Install / uninstall the hourly notes vault sync LaunchAgent.
#   ./scripts/obsidian_sync_install.sh          # install
#   ./scripts/obsidian_sync_install.sh uninstall
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SYNC="$ROOT/scripts/obsidian_vault_sync.sh"
LABEL="local.system-setup.obsidian-vault-sync"
# launchd does not read the shell configuration, so the plist carries the path.
VAULT="${OBSIDIAN_VAULT:-$HOME/Documents/Notes}"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
UID_NUM="$(id -u)"

chmod +x "$SYNC"

xml() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

uninstall() {
  if launchctl print "gui/${UID_NUM}/${LABEL}" >/dev/null 2>&1; then
    launchctl bootout "gui/${UID_NUM}/${LABEL}" 2>/dev/null || true
  fi
  rm -f "$PLIST"
  echo "uninstalled $LABEL"
}

install() {
  mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
  uninstall >/dev/null 2>&1 || true

  cat >"$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$(xml "$SYNC")</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>OBSIDIAN_VAULT</key>
    <string>$(xml "$VAULT")</string>
  </dict>
  <key>StartInterval</key>
  <integer>3600</integer>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$(xml "$HOME")/Library/Logs/obsidian-vault-sync.launchd.out.log</string>
  <key>StandardErrorPath</key>
  <string>$(xml "$HOME")/Library/Logs/obsidian-vault-sync.launchd.err.log</string>
</dict>
</plist>
EOF

  launchctl bootstrap "gui/${UID_NUM}" "$PLIST"
  echo "installed $LABEL (hourly) → $SYNC"
  echo "vault: $VAULT"
  [[ -d "$VAULT/.git" ]] || echo "warning: the vault is not a git repository; syncs will be skipped" >&2
  echo "manual run: make obsidian-sync"
  echo "logs: ~/Library/Logs/obsidian-vault-sync.log"
}

case "${1:-install}" in
  install) uninstall >/dev/null 2>&1 || true; install ;;
  uninstall) uninstall ;;
  *)
    echo "usage: $0 [install|uninstall]" >&2
    exit 1
    ;;
esac
