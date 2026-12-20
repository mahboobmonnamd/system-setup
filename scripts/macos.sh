#!/usr/bin/env bash
# Optional, user-scoped macOS preferences. Actual preference keys are best-effort
# implementation details; verify the corresponding UI after applying.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

mode=apply
if [[ $# == 1 && $1 == --plan ]]; then
  mode=plan
elif [[ $# != 0 ]]; then
  echo "Usage: scripts/macos.sh [--plan]" >&2; exit 2
fi

MACOS_SETTINGS=${MACOS_SETTINGS:-developer}
DOCK_SIZE=${DOCK_SIZE:-preserve}
DOCK_POSITION=${DOCK_POSITION:-preserve}
DOCK_AUTOHIDE=${DOCK_AUTOHIDE:-preserve}
CURATED_DOCK=${CURATED_DOCK:-0}
HOT_CORNERS=${HOT_CORNERS:-0}
KEY_REPEAT=${KEY_REPEAT:-preserve}
TRACKPAD_GESTURES=${TRACKPAD_GESTURES:-0}
# This is our developer preference, not the factory macOS default.
if [[ $MACOS_SETTINGS == developer ]]; then
  SCREENSHOT_TARGET=${SCREENSHOT_TARGET:-clipboard}
else
  SCREENSHOT_TARGET=${SCREENSHOT_TARGET:-preserve}
fi
RELOAD_UI=${RELOAD_UI:-0}
DEV_TERMINAL=${DEV_TERMINAL:-auto}
DEV_EDITOR=${DEV_EDITOR:-auto}
PROFILE=${PROFILE:-personal}
PROFILES=${PROFILES:-developer}
CAPABILITIES=${CAPABILITIES:-}
SKIP=${SKIP:-}
MACOS_SKIP=${MACOS_SKIP:-}
# Match the same space-separated selector convention as the package plan.
MACOS_SKIP=${MACOS_SKIP//$'\t'/ }
MACOS_SKIP=${MACOS_SKIP//$'\n'/ }

invalid() { echo "Invalid setting: $1" >&2; exit 2; }
case "$MACOS_SETTINGS" in developer|basic) ;; *) invalid MACOS_SETTINGS;; esac
if [[ $DOCK_SIZE != preserve ]]; then
  if ! [[ $DOCK_SIZE =~ ^[1-9][0-9]{1,2}$ ]] || (( DOCK_SIZE < 16 || DOCK_SIZE > 128 )); then
    invalid DOCK_SIZE
  fi
fi
case "$DOCK_POSITION" in preserve|bottom|left|right) ;; *) invalid DOCK_POSITION;; esac
case "$DOCK_AUTOHIDE" in preserve|true|false) ;; *) invalid DOCK_AUTOHIDE;; esac
case "$SCREENSHOT_TARGET" in preserve|clipboard|file) ;; *) invalid SCREENSHOT_TARGET;; esac
case "$KEY_REPEAT" in preserve|fast) ;; *) invalid KEY_REPEAT;; esac
case "$PROFILE" in personal|work) ;; *) invalid PROFILE;; esac
case "$DEV_TERMINAL" in auto|seyal|existing) ;; *) invalid DEV_TERMINAL;; esac
case "$DEV_EDITOR" in auto|neovim|vscode|existing) ;; *) invalid DEV_EDITOR;; esac
for flag in "$CURATED_DOCK" "$HOT_CORNERS" "$TRACKPAD_GESTURES" "$RELOAD_UI"; do
  case "$flag" in 0|1) ;; *) invalid "boolean option (must be 0 or 1)";; esac
done

# Validate preference groups before even considering a backup or write.
read -r -a skip_groups <<< "$MACOS_SKIP"
if [[ -n ${skip_groups[0]:-} ]]; then
  for group in "${skip_groups[@]}"; do
    case "$group" in finder|text|keyboard|dock|trackpad|screenshots) ;; *) invalid "MACOS_SKIP=$group";; esac
  done
fi
enabled() { [[ " $MACOS_SKIP " != *" $1 "* ]]; }

if [[ $mode == apply ]]; then
  [[ "$(uname -s)" == Darwin && $EUID != 0 ]] || {
    echo "Apply only in the intended non-root macOS user session." >&2; exit 1;
  }
fi

run() {
  if [[ $mode == plan ]]; then
    printf '  '; printf '%q ' "$@"; printf '\n'
  else
    "$@"
  fi
}

# Curated Dock selection: use the same resolved packages and manual SDK choices
# as the software plan, then consider only installed application paths.
dock_paths=()
select_first_app() {
  local app
  for app in "$@"; do
    if [[ -d "$app" ]]; then dock_paths+=("$app"); return 0; fi
  done
  return 0
}
select_curated_dock() {
  dock_paths=()
  select_first_app "/System/Applications/Apps.app" "/System/Applications/Launchpad.app" "/Applications/Launchpad.app"
  select_first_app "/Applications/Safari.app" "/System/Applications/Safari.app" \
    "/System/Volumes/Preboot/Cryptexes/App/System/Applications/Safari.app"
  case " $dock_selection " in
    *" seyal "*) select_first_app "/Applications/Seyal.app" "/System/Applications/Utilities/Terminal.app" "/Applications/Utilities/Terminal.app";;
    *) select_first_app "/System/Applications/Utilities/Terminal.app" "/Applications/Utilities/Terminal.app";;
  esac
  if [[ " $dock_selection " == *" vscode "* ]]; then select_first_app "/Applications/Visual Studio Code.app"; fi
  if [[ " $dock_selection " == *" ios "* ]]; then select_first_app "/Applications/Xcode.app"; fi
  if [[ " $dock_selection " == *" android "* ]]; then select_first_app "/Applications/Android Studio.app"; fi
}
# End curated Dock selection

# Compute the effective preference groups once. A skipped group overrides
# both the recommended values and any explicit options in that group.
finder=0; text_input=0; keyboard=0; repeat=0; dock=0; gestures=0; screenshot=0; pins=0
if enabled finder; then finder=1; fi
if [[ $MACOS_SETTINGS == developer ]] && enabled text; then text_input=1; fi
if [[ $MACOS_SETTINGS == developer ]] && enabled keyboard; then keyboard=1; fi
if [[ $KEY_REPEAT == fast ]] && enabled keyboard; then repeat=1; fi
if enabled dock && [[ $MACOS_SETTINGS == developer || $DOCK_SIZE != preserve || $DOCK_POSITION != preserve ||
                     $DOCK_AUTOHIDE != preserve || $HOT_CORNERS == 1 ]]; then
  dock=1
fi
if [[ $TRACKPAD_GESTURES == 1 ]] && enabled trackpad; then gestures=1; fi
if [[ $SCREENSHOT_TARGET != preserve ]] && enabled screenshots; then screenshot=1; fi
if [[ $CURATED_DOCK == 1 ]] && enabled dock; then
  # Validate all package selectors and compute the entire installed app list
  # before touching any preferences. No inventory or package installation.
  if [[ "$(uname -s)" == Darwin ]] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
    echo "Install Command Line Tools before previewing the curated Dock (Python is required)." >&2
    exit 1
  fi
  script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
  dock_selection=$(PROFILE="$PROFILE" PROFILES="$PROFILES" CAPABILITIES="$CAPABILITIES" SKIP="$SKIP" \
    DEV_TERMINAL="$DEV_TERMINAL" DEV_EDITOR="$DEV_EDITOR" python3 -B "$script_dir/profiles.py" dock-selection)
  select_curated_dock
  if [[ -n ${dock_paths[0]:-} ]]; then pins=1; dock=1; fi
fi

# Back up only the domains that can be changed by this invocation.
domains=()
if (( finder || text_input || keyboard || repeat || gestures )); then domains+=(NSGlobalDomain); fi
if (( finder )); then domains+=(com.apple.finder); fi
if (( dock )); then domains+=(com.apple.dock); fi
if (( gestures )); then domains+=(com.apple.driver.AppleBluetoothMultitouch.trackpad com.apple.AppleMultitouchTrackpad); fi
if (( screenshot )); then domains+=(com.apple.screencapture); fi

# Backup helper: only a confirmed absent domain may be skipped.
backup_domain() {
  local domain="$1" error_file="$backup/.read-error"
  if LC_ALL=C defaults read "$domain" >/dev/null 2>"$error_file"; then
    if ! defaults export "$domain" "$backup/$domain.plist" || [[ ! -s "$backup/$domain.plist" ]] ||
       ! plutil -lint "$backup/$domain.plist" >/dev/null; then
      echo "Could not back up $domain; no preference writes attempted." >&2
      return 1
    fi
  elif grep -qi 'does not exist' "$error_file"; then
    printf '%s\n' "$domain" >> "$backup/absent-domains.txt"
  else
    echo "Could not inspect $domain; no preference writes attempted." >&2
    return 1
  fi
  rm -f -- "$error_file"
}
# End backup helper

if [[ $mode == plan ]]; then
  echo "==> Preview ($MACOS_SETTINGS). No preferences, files, or services changed."
  echo "  Excluded preference groups: ${MACOS_SKIP:-none}"
  if [[ -n ${domains[0]:-} ]]; then
    echo "  Back up these preference domains before apply: ${domains[*]}"
  else
    echo "  No preference domains selected."
  fi
elif [[ -n ${domains[0]:-} ]]; then
  umask 077
  state="${XDG_STATE_HOME:-$HOME/.local/state}/system-setup/macos"
  [[ $state == /* ]] || { echo "Settings backup location must be absolute." >&2; exit 1; }
  mkdir -p -- "$state"
  backup="$(mktemp -d "$state/preferences.XXXXXXXX")"
  for domain in "${domains[@]}"; do backup_domain "$domain"; done
  echo "Previous preference domains saved privately to $backup"
  trap 'echo "Settings apply stopped; review partial changes and backup: $backup" >&2' ERR
else
  echo "No preference changes selected."
fi

if (( finder )); then
  echo "==> Common Finder preferences"
  run defaults write NSGlobalDomain AppleShowAllExtensions -bool true
  run defaults write com.apple.finder FXEnableExtensionChangeWarning -bool true
  run defaults write com.apple.finder ShowPathbar -bool true
  run defaults write com.apple.finder ShowStatusBar -bool true
  if [[ $MACOS_SETTINGS == developer ]]; then
    run defaults write com.apple.finder FXPreferredViewStyle -string Nlsv
    run defaults write com.apple.finder _FXSortFoldersFirst -bool true
    run defaults write com.apple.finder FXDefaultSearchScope -string SCcf
  fi
fi

if (( text_input )); then
  echo "==> Developer text input (straight punctuation, no automatic code correction)"
  run defaults write NSGlobalDomain NSAutomaticCapitalizationEnabled -bool false
  run defaults write NSGlobalDomain NSAutomaticQuoteSubstitutionEnabled -bool false
  run defaults write NSGlobalDomain NSAutomaticDashSubstitutionEnabled -bool false
  run defaults write NSGlobalDomain NSAutomaticSpellingCorrectionEnabled -bool false
  run defaults write NSGlobalDomain NSAutomaticPeriodSubstitutionEnabled -bool false
fi
if (( keyboard )); then run defaults write NSGlobalDomain AppleKeyboardUIMode -int 3; fi
if enabled dock && [[ $MACOS_SETTINGS == developer ]]; then
  echo "==> Developer Dock and desktop navigation"
  run defaults write com.apple.dock show-recents -bool false
  run defaults write com.apple.dock mru-spaces -bool false
  run defaults write com.apple.dock show-process-indicators -bool true
fi

if (( repeat )); then
  # Explicit because disabling press-and-hold also disables accent entry.
  echo "==> Optional fast key repeat"
  run defaults write NSGlobalDomain ApplePressAndHoldEnabled -bool false
  run defaults write NSGlobalDomain KeyRepeat -int 2
  run defaults write NSGlobalDomain InitialKeyRepeat -int 15
fi

if (( gestures )); then
  echo "==> Optional trackpad gestures"
  run defaults write com.apple.driver.AppleBluetoothMultitouch.trackpad Clicking -bool true
  run defaults write NSGlobalDomain com.apple.mouse.tapBehavior -int 1
  run defaults write com.apple.AppleMultitouchTrackpad TrackpadThreeFingerDrag -bool true
  run defaults write com.apple.driver.AppleBluetoothMultitouch.trackpad TrackpadThreeFingerDrag -bool true
fi

if enabled dock && [[ $DOCK_SIZE != preserve ]]; then run defaults write com.apple.dock tilesize -int "$DOCK_SIZE"; fi
if enabled dock && [[ $DOCK_POSITION != preserve ]]; then run defaults write com.apple.dock orientation -string "$DOCK_POSITION"; fi
if enabled dock && [[ $DOCK_AUTOHIDE != preserve ]]; then run defaults write com.apple.dock autohide -bool "$DOCK_AUTOHIDE"; fi

if (( pins )); then
  echo "==> Optional curated Dock (replaces pinned apps; previous Dock backed up)"
  tiles=()
  for app in "${dock_paths[@]}"; do
    tiles+=("<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>${app}</string><key>_CFURLStringType</key><integer>0</integer></dict></dict></dict>")
  done
  # Replace once, rather than clearing then appending one tile at a time.
  run defaults write com.apple.dock persistent-apps -array "${tiles[@]}"
elif [[ $CURATED_DOCK == 1 ]] && enabled dock; then
  echo "  No known app paths present; preserve existing pins. On macOS, preview again after installing."
fi
if enabled dock && [[ $HOT_CORNERS == 1 ]]; then
  # Shift + bottom-right shows desktop. Other hot corners are untouched.
  run defaults write com.apple.dock wvous-br-corner -int 4
  run defaults write com.apple.dock wvous-br-modifier -int 131072
fi

if (( screenshot )); then
  echo "==> Screenshot destination: $SCREENSHOT_TARGET (verify in Cmd+Shift+5)"
  if [[ $SCREENSHOT_TARGET == file ]]; then
    run mkdir -p "${HOME}/Screenshots"
    run defaults write com.apple.screencapture location -string "${HOME}/Screenshots"
  fi
  run defaults write com.apple.screencapture target -string "$SCREENSHOT_TARGET"
  run defaults write com.apple.screencapture target-screenshot -string "$SCREENSHOT_TARGET"
fi

if [[ $RELOAD_UI == 1 ]]; then
  if (( finder )); then run killall Finder || true; fi
  if (( dock )); then run killall Dock || true; fi
fi

# Report effective choices (including skips and overrides), not an inventory of
# the user's pre-existing preferences. No saved configuration is silently changed.
choice() {
  local label="$1" selected="$2" value="$3"
  if (( selected )); then printf '  %s: %s\n' "$label" "$value"; else printf '  %s: preserved\n' "$label"; fi
}
echo "==> Settings summary ($mode)"
choice "Finder" "$finder" "$MACOS_SETTINGS defaults (extensions, paths, status)"
choice "Text input" "$text_input" "literal coding punctuation, no automatic corrections"
choice "Keyboard navigation" "$keyboard" "enabled"
choice "Key repeat" "$repeat" "fast (accent entry disabled)"
if enabled dock && [[ $MACOS_SETTINGS == developer ]]; then dock_defaults=1; else dock_defaults=0; fi
choice "Dock navigation" "$dock_defaults" "recent apps hidden, stable Spaces, indicators"
choice "Dock pins" "$pins" "curated installed apps"
if enabled dock; then
  printf '  Dock size / position / autohide: %s / %s / %s\n' "$DOCK_SIZE" "$DOCK_POSITION" "$DOCK_AUTOHIDE"
else
  echo "  Dock size / position / autohide: preserved"
fi
if enabled dock && [[ $HOT_CORNERS == 1 ]]; then corners=1; else corners=0; fi
choice "Hot corners" "$corners" "Shift + bottom-right shows desktop"
choice "Trackpad gestures" "$gestures" "tap to click and three-finger drag"
choice "Screenshot destination" "$screenshot" "$SCREENSHOT_TARGET (verify in Cmd+Shift+5)"
echo "  Appearance, cloud saves, battery, notifications, sharing and privacy: unchanged"
echo "  Customize: docs/install.md#curated-macos-preferences"
echo "  Preview a different destination: make macos-plan SCREENSHOT_TARGET=file"
echo "  Preserve a group: make macos-plan MACOS_SKIP=screenshots"
echo "  Repeat with make macos only after reviewing your complete plan."

cat <<'CHECKLIST'

Review in System Settings (manual; labels vary by macOS release).
  Lock Screen: require password immediately after screen saver/display sleep.
  Privacy & Security: enable FileVault with recovery access; keep Gatekeeper and
    SIP intact; review Full Disk Access, Accessibility, Screen Recording, Automation.
  Network / Firewall: enable as approved; review inbound exceptions, not blanket blocking.
  General / Software Update: enable security/system data updates and plan OS updates.
  General / Sharing: disable unused Remote Login, Screen Sharing, Remote Management,
    and file sharing; retain explicitly required services.
  General / Login Items & Extensions: review individual background apps, not blanket disable.
  Apple Account / iCloud, Siri, AirDrop/Handoff, Spotlight, Analytics, notifications:
    choose according to your needs, privacy and employer policy. Avoid retaining
    secrets in clipboard history; review Spotlight privacy exclusions individually.
  Appearance, Keyboard, Trackpad, Accessibility, Menu Bar / Control Center, Battery:
    choose personal/hardware-specific preferences; optimized charging where supported.
  Desktop & Dock, Finder and Screenshot Options: verify the selected changes visibly.

No security, network, login, account or privacy controls are changed by this script.
CHECKLIST
if [[ $mode == apply ]]; then
  echo "==> Security status (read only)"
  /usr/bin/fdesetup status || echo "Check FileVault in Privacy & Security."
  /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate || echo "Check firewall in System Settings."
  /usr/sbin/softwareupdate --schedule || echo "Check automatic updates in System Settings."
  echo "Done. Log out/in later if needed. Verify each preference in System Settings; preference keys are not public APIs."
fi
