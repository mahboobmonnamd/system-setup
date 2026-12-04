#!/bin/bash
# Link only the cmux, Herdr and Ghostty-theme settings into HOME. Existing files
# are renamed, never overwritten. Needs no extra packages.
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
  ln -s "$source" "$target"
}

link cmux .config/cmux/cmux.json
link herdr .config/herdr/config.toml
link herdr .config/herdr/plugins/pane-numbers
link ghostty .config/ghostty/config

if command -v herdr >/dev/null 2>&1; then
  herdr plugin link "$HOME/.config/herdr/plugins/pane-numbers" ||
    echo "Pane numbers (Ctrl-a q) not linked; run make herdr-plugins inside Herdr." >&2
fi
echo "Linked cmux, Herdr and Ghostty settings."
