#!/usr/bin/env bash
# macOS defaults for a terminal-first developer machine.
# RUN THIS YOURSELF:  make macos   (then log out/in for everything to apply)
# Re-running applies the same preferences. Optional Dock replacement and hot
# corners require explicit opt-in (see below). No applications are uninstalled.

set -euo pipefail

# Machine-specific choices can be supplied on the command line, without committing them.
DOCK_SIZE=${DOCK_SIZE:-56}
DOCK_POSITION=${DOCK_POSITION:-bottom}
DOCK_AUTOHIDE=${DOCK_AUTOHIDE:-false}
CURATED_DOCK=${CURATED_DOCK:-0}
HOT_CORNERS=${HOT_CORNERS:-0}
SCREENSHOT_TARGET=${SCREENSHOT_TARGET:-clipboard}
if ! [[ $DOCK_SIZE =~ ^[0-9]+$ ]] || (( DOCK_SIZE < 16 || DOCK_SIZE > 128 )); then
  echo "DOCK_SIZE must be 16–128" >&2
  exit 2
fi
case "$DOCK_POSITION" in bottom|left|right) ;; *) echo "Invalid DOCK_POSITION" >&2; exit 2;; esac
case "$DOCK_AUTOHIDE" in true|false) ;; *) echo "DOCK_AUTOHIDE must be true or false" >&2; exit 2;; esac
case "$CURATED_DOCK:$HOT_CORNERS" in 0:0|0:1|1:0|1:1) ;; *) echo "CURATED_DOCK and HOT_CORNERS must be 0 or 1" >&2; exit 2;; esac
case "$SCREENSHOT_TARGET" in clipboard|file) ;; *) echo "SCREENSHOT_TARGET must be clipboard or file" >&2; exit 2;; esac
[[ "$(uname -s)" == "Darwin" ]] || { echo "macOS only" >&2; exit 1; }

# Close System Settings so it can't overwrite keys we change mid-run.
osascript -e 'tell application "System Settings" to quit' 2>/dev/null || true

echo "==> Appearance: always light"
# Light mode is represented by the absence of AppleInterfaceStyle.
# These preference keys are implementation details; verify in Appearance.
defaults write NSGlobalDomain AppleInterfaceStyleSwitchesAutomatically -bool false
if defaults read NSGlobalDomain AppleInterfaceStyle >/dev/null 2>&1; then
  defaults delete NSGlobalDomain AppleInterfaceStyle
fi
# Reduce wallpaper tint behind windows while keeping the native macOS style.
defaults write NSGlobalDomain AppleReduceDesktopTinting -bool true

echo "==> Keyboard (the biggest win for terminal/vim work)"
# Holding a key REPEATS it (jjjj) instead of showing the accent popup — vital for vim
defaults write NSGlobalDomain ApplePressAndHoldEnabled -bool false
# Fastest key repeat + shortest delay (System Settings only goes half this fast)
defaults write NSGlobalDomain KeyRepeat -int 2
defaults write NSGlobalDomain InitialKeyRepeat -int 15
# Don't "correct" code: no auto-capitalize, smart quotes, autocorrect, or
# period-on-double-space
defaults write NSGlobalDomain NSAutomaticCapitalizationEnabled -bool false
defaults write NSGlobalDomain NSAutomaticQuoteSubstitutionEnabled -bool false
defaults write NSGlobalDomain NSAutomaticSpellingCorrectionEnabled -bool false
defaults write NSGlobalDomain NSAutomaticPeriodSubstitutionEnabled -bool false
# Tab through EVERY control in dialogs, not just text boxes (keyboard-first)
defaults write NSGlobalDomain AppleKeyboardUIMode -int 3

echo "==> Trackpad"
# Tap to click
defaults write com.apple.driver.AppleBluetoothMultitouch.trackpad Clicking -bool true
defaults write NSGlobalDomain com.apple.mouse.tapBehavior -int 1
# Three-finger drag (move windows/select text without pressing down)
defaults write com.apple.AppleMultitouchTrackpad TrackpadThreeFingerDrag -bool true
defaults write com.apple.driver.AppleBluetoothMultitouch.trackpad TrackpadThreeFingerDrag -bool true

echo "==> Finder"
defaults write NSGlobalDomain AppleShowAllExtensions -bool true   # always show .ext
# Keep the confirmation when changing a filename extension.
defaults write com.apple.finder FXEnableExtensionChangeWarning -bool true
defaults write com.apple.finder ShowPathbar -bool true            # path at bottom
defaults write com.apple.finder ShowStatusBar -bool true          # item count/space
defaults write com.apple.finder FXPreferredViewStyle -string "Nlsv"  # list view
defaults write com.apple.finder _FXSortFoldersFirst -bool true    # folders on top
defaults write com.apple.finder FXDefaultSearchScope -string "SCcf"  # search current dir
chflags nohidden "${HOME}/Library"                                # un-hide ~/Library
# New windows open in ~/Developer
mkdir -p "${HOME}/Developer"
defaults write com.apple.finder NewWindowTarget -string "PfLo"
defaults write com.apple.finder NewWindowTargetPath -string "file://${HOME}/Developer/"
# Don't litter .DS_Store on network shares / USB drives
defaults write com.apple.desktopservices DSDontWriteNetworkStores -bool true
defaults write com.apple.desktopservices DSDontWriteUSBStores -bool true
# Show mounted drives/servers on the Desktop (handy for USB installers, shares)
defaults write com.apple.finder ShowExternalHardDrivesOnDesktop -bool true
defaults write com.apple.finder ShowRemovableMediaOnDesktop -bool true
defaults write com.apple.finder ShowMountedServersOnDesktop -bool true

echo "==> Dock"
defaults write com.apple.dock autohide -bool "$DOCK_AUTOHIDE"
defaults write com.apple.dock tilesize -int "$DOCK_SIZE"
defaults write com.apple.dock orientation -string "$DOCK_POSITION"
defaults write com.apple.dock autohide-delay -float 0      # appears instantly
defaults write com.apple.dock autohide-time-modifier -float 0.4
defaults write com.apple.dock show-recents -bool false     # no recent-apps section
defaults write com.apple.dock showhidden -bool true         # hidden apps' icons go translucent
defaults write com.apple.dock mru-spaces -bool false        # don't auto-rearrange Spaces/desktops
defaults write com.apple.dock magnification -bool false    # stable target sizes
defaults write com.apple.dock minimize-to-application -bool true
defaults write com.apple.dock show-process-indicators -bool true

# Opt-in: replace pinned applications, retaining only installed apps from this list.
# Run after make personal so the apps are present. Back up the current Dock domain.
if [[ $CURATED_DOCK == 1 ]]; then
  backup="$HOME/Library/Preferences/com.apple.dock.pre-setup.$(date +%Y%m%d%H%M%S).plist"
  defaults export com.apple.dock "$backup"
  defaults write com.apple.dock persistent-apps -array
  # Multiple paths can refer to the same system app; pin only the first that exists.
  dock_pin_first() {
    local app
    for app in "$@"; do
      if [[ -d "$app" ]]; then
        defaults write com.apple.dock persistent-apps -array-add \
          "<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>${app}</string><key>_CFURLStringType</key><integer>0</integer></dict></dict></dict>"
        break
      fi
    done
  }
  dock_pin_first "/System/Applications/Apps.app" "/System/Applications/Launchpad.app" "/Applications/Launchpad.app"
  dock_pin_first "/Applications/Safari.app" "/System/Applications/Safari.app" \
    "/System/Volumes/Preboot/Cryptexes/App/System/Applications/Safari.app"
  for app in \
    "/Applications/cmux.app" \
    "/Applications/Brave Browser.app" \
    "/Applications/Obsidian.app" \
    "/Applications/Bitwarden.app"; do
    dock_pin_first "$app"
  done
  echo "Previous Dock saved to $backup"
fi

# Opt-in: Shift + bottom-right corner shows the Desktop (action 4).
# Leave all other corners untouched; the modifier avoids accidental activation.
if [[ $HOT_CORNERS == 1 ]]; then
  defaults write com.apple.dock wvous-br-corner -int 4
  defaults write com.apple.dock wvous-br-modifier -int 131072
fi

echo "==> Screenshots: $SCREENSHOT_TARGET (file fallback: ~/Screenshots)"
mkdir -p "${HOME}/Screenshots"
defaults write com.apple.screencapture location -string "${HOME}/Screenshots"
# macOS has used both preference names; these are not a stable public API.
# Verify the destination in Cmd+Shift+5 > Options on the actual Mac.
defaults write com.apple.screencapture target -string "$SCREENSHOT_TARGET"
defaults write com.apple.screencapture target-screenshot -string "$SCREENSHOT_TARGET"
defaults write com.apple.screencapture disable-shadow -bool true

echo "==> Save panels + snappier animations"
defaults write NSGlobalDomain NSNavPanelExpandedStateForSaveMode -bool true
defaults write NSGlobalDomain NSNavPanelExpandedStateForSaveMode2 -bool true
defaults write NSGlobalDomain NSDocumentSaveNewDocumentsToCloud -bool false

# Security-sensitive controls are intentionally not changed by undocumented
# preference writes, sudo, or UI scripting. Show read-only status where possible.
echo "==> Security status (read only)"
/usr/bin/fdesetup status || echo "Check FileVault in Privacy & Security."
/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate || echo "Check firewall in System Settings."
/usr/sbin/softwareupdate --schedule || echo "Check automatic updates in System Settings."
# Faster window open/resize animations (feels snappier, not disabled entirely)
defaults write NSGlobalDomain NSAutomaticWindowAnimationsEnabled -bool true
defaults write NSGlobalDomain NSWindowResizeTime -float 0.001

echo "==> Apps (Activity Monitor / Printer / Photos)"
# Activity Monitor: open its window on launch, show ALL processes, sort by CPU
defaults write com.apple.ActivityMonitor OpenMainWindow -bool true
defaults write com.apple.ActivityMonitor IconType -int 5          # CPU-usage Dock icon
defaults write com.apple.ActivityMonitor ShowCategory -int 0
defaults write com.apple.ActivityMonitor SortColumn -string "CPUUsage"
defaults write com.apple.ActivityMonitor SortDirection -int 0
# Quit the printer queue app automatically once jobs finish
defaults write com.apple.print.PrintingPrefs "Quit When Finished" -bool true
# Don't auto-launch Photos when a phone/camera/SD card is connected
defaults -currentHost write com.apple.ImageCapture disableHotPlug -bool true

echo "==> Menu bar / Control Center"
# Show the battery PERCENTAGE in the menu bar (Big Sur..Tahoe live under
# Control Center; the second key covers older builds — harmless either way).
defaults -currentHost write com.apple.controlcenter BatteryShowPercentage -bool true
defaults write com.apple.menuextra.battery ShowPercent -string "YES"

# Apply what can be applied live
killall Finder Dock SystemUIServer ControlCenter 2>/dev/null || true
echo "Done. Log out and back in for keyboard/trackpad changes to fully apply."
echo "Verify screenshot destination in Cmd+Shift+5 > Options (Clipboard or Other Location)."
echo "Verify battery percentage in System Settings > Control Center or Menu Bar."
cat <<'CHECKLIST'

Manual verification in System Settings (names vary by macOS release):
  Appearance: Light, not Auto; adjust text size under Displays/Accessibility.
  Spotlight: on personal Macs with macOS 26.1+, enable clipboard history
    and select 7 days. Clear history after accidental secret copies.
    On work Macs follow employer retention policy.
  Desktop & Dock: use native window tiling; check desired Dock and hot corners.
  Menu Bar / Control Center: battery percentage, Wi-Fi and essential items.
  Lock Screen: require password immediately after screen saver/display sleep;
    select a practical idle timeout (for example 5 minutes).
  Privacy & Security: FileVault on; review Full Disk Access, Accessibility,
    Screen Recording and Automation. Grant only for a specific need.
  Network / Firewall: on; review incoming exceptions, not blanket blocking.
  General / Software Update: automatic security/system data updates enabled;
    install macOS updates when convenient, after saving work.
  General / Sharing: Remote Login, Screen Sharing and other services off
    unless explicitly needed.
  General / Login Items & Extensions: keep only required background items.
  Battery / Charging: set Charge Limit to 80% on Apple Silicon with macOS
    Tahoe 26.4 or later (Apple-supported UI); otherwise use optimized charging.
    https://support.apple.com/en-in/102338
  Focus / Notifications: set Development, Meetings and Personal modes;
    keep urgent contacts and calendar reminders available.
  Spotlight / Search Privacy: exclude only known disposable build/cache
    folders if indexing causes a problem. Do not exclude the entire home or
    Developer directory.
  Finder: drag Developer, Documents, Downloads and Screenshots into Favorites.
  Browser: separate personal and development profiles; never put work
    credentials or agent tokens in a personal browser profile.

No accounts, passwords, privacy grants, update schedules or network services
were changed by these checks.
CHECKLIST
