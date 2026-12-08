#!/usr/bin/env bash
# Build and install the optional desktop monitor. Nothing else in setup depends on it.
#   desktop/macos/install.sh              install, reading this Mac and the managed Linux VM
#   desktop/macos/install.sh --mac-only   install without the VM
#   desktop/macos/install.sh --uninstall
# DEST overrides the install folder (default ~/Applications).
set -euo pipefail
umask 022

if [[ $(uname -s) != Darwin ]]; then
  echo "The desktop monitor builds on macOS only." >&2
  exit 1
fi
source_dir=$(cd "$(dirname "$0")" && pwd -P)
repo=$(cd "$source_dir/../.." && pwd -P)
app="${DEST:-$HOME/Applications}/DevMonitor.app"
[[ $app == /* ]] || app="$PWD/$app"
identifier=io.github.system-setup.devmonitor
# Claude Code reports subscription limits only to a status line command.
installed_script="$app/Contents/Resources/devmon.py"
mode=${1:-}
case $mode in ""|--mac-only|--uninstall) ;; *) echo "Unknown option: $mode" >&2; exit 2 ;; esac

# Only ever replace or remove our own bundle.
if [[ -e $app ]]; then
  found=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$app/Contents/Info.plist" 2>/dev/null || true)
  if [[ $found != "$identifier" ]]; then
    echo "Refusing to touch $app: it is not this application." >&2
    exit 1
  fi
fi
if [[ $mode == --uninstall ]]; then
  /usr/bin/python3 -I "$repo/scripts/devmon.py" configure-statusline --remove --script "$installed_script" ||
    echo "Remove the statusLine entry from your Claude Code settings by hand." >&2
  rm -rf -- "$app"
  echo "Removed $app. Settings remain in ~/Library/Application Support/DevMonitor."
  exit 0
fi

if ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "Install the Xcode Command Line Tools first: xcode-select --install" >&2
  exit 1
fi
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
bundle="$build/DevMonitor.app"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
xcrun swiftc -O -parse-as-library -target "$(uname -m)-apple-macos13.0" \
  -o "$bundle/Contents/MacOS/DevMonitor" "$source_dir/DevMonitor.swift"
# Native Finder/app icon; menu bar uses a separate monochrome template symbol.
iconset="$build/DevMonitor.iconset"
mkdir -p "$iconset"
for size in 16 32 128 256 512; do
  /usr/bin/sips -z "$size" "$size" "$source_dir/DevMonitor.png" --out "$iconset/icon_${size}x${size}.png" >/dev/null
  /usr/bin/sips -z "$((size * 2))" "$((size * 2))" "$source_dir/DevMonitor.png" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
/usr/bin/iconutil -c icns "$iconset" -o "$bundle/Contents/Resources/DevMonitor.icns"
cp "$source_dir/Info.plist" "$bundle/Contents/Info.plist"
cp "$repo/scripts/devmon.py" "$bundle/Contents/Resources/devmon.py"
if [[ $mode != --mac-only ]]; then
  printf '%s\n' "$repo/scripts/devctl" > "$bundle/Contents/Resources/devctl-path.txt"
fi
codesign --force --sign - "$bundle"
mkdir -p "$(dirname "$app")"
rm -rf -- "$app"
mv "$bundle" "$app"
echo "Installed $app"
/usr/bin/python3 -I "$installed_script" configure-statusline --script "$installed_script" ||
  echo "Claude limits on this Mac stay unavailable until its status line is set; see desktop/macos/README.md." >&2
echo "Start it with: open \"$app\"  (quit a running copy first)"
