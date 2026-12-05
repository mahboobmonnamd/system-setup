#!/bin/bash
# Link the cmux and Herdr settings and the Ghostty-format terminal settings cmux reads into HOME;
# existing files are renamed, never overwritten. Then add the shared agent instructions beside
# your own (agents/global/install.py). Needs no extra packages.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
stamp="$(date +%Y%m%d%H%M%S)"

link() {
  local source="$repo/stow/$1/$2" target="$HOME/$2"
  mkdir -p "$(dirname "$target")"
  if [[ -e $target && $target -ef $source ]]; then
    return
  fi
  if [[ -e $target || -L $target ]]; then
    mv -n "$target" "$target.pre-setup.$stamp.bak"
    echo "Kept previous $target as $target.pre-setup.$stamp.bak"
  fi
  # A relative link is one GNU stow recognizes, so make dotfiles works afterwards.
  ln -s "$(/usr/bin/python3 -c 'import os, sys; print(os.path.relpath(sys.argv[1], os.path.realpath(sys.argv[2])))' \
    "$source" "$(dirname "$target")")" "$target"
}

link cmux .config/cmux/cmux.json
link herdr .config/herdr/config.toml
link ghostty .config/ghostty/config

# The pane-numbers plugin was removed: drop the dead link an earlier revision left behind
# (only a dangling link into a copy of this repository) and unregister the plugin.
for old in "$HOME/.config/herdr/plugins/pane-numbers" "$HOME/.config/herdr/plugins"; do
  if [[ -L $old && ! -e $old && $(readlink "$old") == *stow/herdr/.config/herdr/plugins* ]]; then
    rm "$old"
  fi
done
if grep -qs '"system-setup.pane-numbers"' "$HOME/.config/herdr/plugins.json" &&
  command -v herdr >/dev/null 2>&1; then
  herdr plugin unlink system-setup.pane-numbers >/dev/null 2>&1 ||
    echo "With Herdr running, remove the old plugin: herdr plugin unlink system-setup.pane-numbers" >&2
fi
# Ghostty and cmux also read these files, which can override the linked clipboard
# settings. They are reported, never edited.
unsafe=0
support="$HOME/Library/Application Support/com.mitchellh.ghostty"
for override in "$HOME/.config/ghostty/config.ghostty" "$support/config" "$support/config.ghostty"; do
  [[ -f $override ]] || continue
  if grep -E '^[[:space:]]*clipboard-(read|write)[[:space:]]*=' "$override" |
    grep -qvE '^[[:space:]]*(clipboard-read[[:space:]]*=[[:space:]]*"?deny"?|clipboard-write[[:space:]]*=[[:space:]]*"?(deny|ask)"?)[[:space:]]*
    echo "Remove the clipboard settings that allow guest access from: $override" >&2
    unsafe=1
  fi
done

echo "Linked cmux, Herdr and terminal settings."
/usr/bin/python3 -I "$repo/agents/global/install.py" || unsafe=1
exit "$unsafe"
; then
    echo "Remove the clipboard settings that allow guest access from: $override" >&2
    unsafe=1
  fi
done

echo "Linked cmux, Herdr and terminal settings."
/usr/bin/python3 -I "$repo/agents/global/install.py" || unsafe=1
exit "$unsafe"
