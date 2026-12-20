#!/bin/bash
# Prepare only selected packages. Do not change the account's login shell.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
# shellcheck source=scripts/login_shell.sh
source "$root/scripts/login_shell.sh"
read -r -a requested <<< "${PACKAGES:-}"
selected=()
if [[ -z ${requested[0]:-} ]]; then
  echo "No dotfile packages selected."
  exit 0
fi
for package in "${requested[@]}"; do
  if [[ $package == herdr && $(uname -s) == Darwin ]]; then
    echo "The herdr package configures the Lima guest only; it is not linked on macOS." >&2
    exit 2
  fi
  if [[ ! $package =~ ^[a-zA-Z0-9_-]+$ || ! -d "$root/stow/$package" ]]; then
    echo "Unknown dotfile package: $package" >&2
    exit 2
  fi
done
for package in "${requested[@]}"; do
  if [[ $package == zsh ]] && ! zsh_login_shell; then continue; fi
  selected+=("$package")
done
if [[ -z ${selected[0]:-} ]]; then
  echo "No dotfile packages to link."
  exit 0
fi
moved_from=""
moved_to=""
# Anything moved aside for Stow goes back if Stow then fails, so a failed run changes nothing.
restore() {
  if [[ -n $moved_to && -e $moved_to && ! -e $moved_from && ! -L $moved_from ]]; then
    mv -- "$moved_to" "$moved_from" && echo "Restored $moved_from after the Stow failure."
  fi
}
for package in "${selected[@]}"; do
  # Avoid Stow folding the shared .config or .ssh into the repo.
  if [[ -d "$root/stow/$package/.config" ]]; then mkdir -p "$HOME/.config"; fi
  case "$package" in
    zsh)
      mkdir -p "$HOME/.config/zsh"
      local_env="$HOME/.config/zsh/env.local.zsh"
      if [[ ! -e $local_env && ! -L $local_env ]]; then
        cp "$root/stow/zsh/.config/zsh/env.local.zsh.example" "$local_env"
      fi
      ;;
    ssh)
      mkdir -p "$HOME/.ssh"
      chmod 700 "$HOME/.ssh"
      # Preserve existing local overrides, even their modification time.
      if [[ ! -e "$HOME/.ssh/config.local" && ! -L "$HOME/.ssh/config.local" ]]; then
        (umask 077; touch "$HOME/.ssh/config.local")
      fi
      # Preserve the previous opt-in SSH backup workflow.
      if [[ -e "$HOME/.ssh/config" && ! -L "$HOME/.ssh/config" ]]; then
        bak=$(mktemp "$HOME/.ssh/config.pre-stow.$(date +%Y%m%d%H%M%S).XXXXXXXX")
        mv "$HOME/.ssh/config" "$bak"
        moved_from="$HOME/.ssh/config"
        moved_to="$bak"
        echo "Moved existing ~/.ssh/config -> $bak (merge into ~/.ssh/config.local if needed)"
      fi
      ;;
  esac
done
if ! stow --dir="$root/stow" --target="$HOME" --restow "${selected[@]}"; then
  restore
  echo "Stow failed; existing files were not replaced. Resolve the conflict above and rerun." >&2
  exit 1
fi
printf 'Linked dotfile packages: %s\n' "${selected[*]}"
