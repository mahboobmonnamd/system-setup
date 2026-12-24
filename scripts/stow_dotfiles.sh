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
for package in "${selected[@]}"; do
  # Avoid Stow folding the shared .config or .ssh into the repo.
  if [[ -d "$root/stow/$package/.config" ]]; then
    if [[ -L "$HOME/.config" ]]; then
      echo "Review symlinked ~/.config before linking dotfiles." >&2
      exit 1
    fi
    mkdir -p "$HOME/.config"
  fi
  case "$package" in
    zsh)
      if [[ -L "$HOME/.config/zsh" ]]; then
        echo "Review symlinked ~/.config/zsh before linking dotfiles." >&2
        exit 1
      fi
      mkdir -p "$HOME/.config/zsh"
      local_env="$HOME/.config/zsh/env.local.zsh"
      if [[ ! -e $local_env && ! -L $local_env ]]; then
        cp "$root/stow/zsh/.config/zsh/env.local.zsh.example" "$local_env"
      fi
      ;;
    ssh)
      if [[ -L "$HOME/.ssh" ]]; then
        echo "Review symlinked ~/.ssh before linking dotfiles." >&2
        exit 1
      fi
      mkdir -p "$HOME/.ssh"
      chmod 700 "$HOME/.ssh"
      # Preserve existing local overrides, even their modification time.
      if [[ ! -e "$HOME/.ssh/config.local" && ! -L "$HOME/.ssh/config.local" ]]; then
        (umask 077; touch "$HOME/.ssh/config.local")
      fi
      ;;
  esac
done
if ! stow --dir="$root/stow" --target="$HOME" --no-folding \
  --ignore='(^|/)identity-(personal|work)\.gitconfig$' --ignore='(^|/)allowed_signers$' \
  --restow "${selected[@]}"; then
  echo "Stow failed; existing files were not replaced. Review the conflict and follow docs/install.md (existing configurations); rerun only after migration." >&2
  exit 1
fi
printf 'Linked dotfile packages: %s\n' "${selected[*]}"
