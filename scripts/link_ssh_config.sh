#!/usr/bin/env bash
# Link only this repository's public SSH defaults. No GNU Stow dependency.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source_config="$root/stow/ssh/.ssh/config"
ssh_dir="$HOME/.ssh"
target_config="$ssh_dir/config"

mkdir -p "$ssh_dir"
chmod 700 "$ssh_dir"

if [[ ! -e "$ssh_dir/config.local" && ! -L "$ssh_dir/config.local" ]]; then
  (umask 077; touch "$ssh_dir/config.local")
fi

if [[ -L "$target_config" ]]; then
  link_path="$(readlink "$target_config")"
  if [[ "$link_path" != /* ]]; then
    link_path="$ssh_dir/$link_path"
  fi
  if resolved_dir="$(cd "$(dirname "$link_path")" 2>/dev/null && pwd -P)" &&
      [[ "$resolved_dir/$(basename "$link_path")" == "$source_config" ]]; then
    echo "Managed SSH config already linked."
    exit 0
  fi
  echo "Refusing to replace existing SSH config symlink: $target_config -> $(readlink "$target_config")" >&2
  echo "Inspect it and move any local settings to ~/.ssh/config.local before retrying." >&2
  exit 1
fi

if [[ -e "$target_config" ]]; then
  backup="$(mktemp "$ssh_dir/config.pre-stow.$(date +%Y%m%d%H%M%S).XXXXXXXX")"
  mv "$target_config" "$backup"
  echo "Moved existing ~/.ssh/config -> $backup (merge local entries into ~/.ssh/config.local if needed)"
fi

ln -s "$source_config" "$target_config"
echo "Linked managed SSH config: $target_config"
