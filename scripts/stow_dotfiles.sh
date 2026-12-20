#!/bin/bash
# Prepare only selected packages. Do not change the account's login shell.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
# shellcheck source=scripts/login_shell.sh
source "$root/scripts/login_shell.sh"
read -r -a requested <<< "${PACKAGES:-}"
selected=()
linked_ssh=0
if [[ -z ${requested[0]:-} ]]; then
  echo "No dotfile packages selected."
  exit 0
fi
for package in "${requested[@]}"; do
  if [[ ! $package =~ ^[a-zA-Z0-9_-]+$ || ! -d "$root/stow/$package" ]]; then
    echo "Unknown dotfile package: $package" >&2
    exit 2
  fi
done
for package in "${requested[@]}"; do
  if [[ $package == zsh ]] && ! zsh_login_shell; then continue; fi
  if [[ $package == ssh ]]; then
    bash "$root/scripts/link_ssh_config.sh"
    linked_ssh=1
    continue
  fi
  selected+=("$package")
done
if [[ -z ${selected[0]:-} ]]; then
  if [[ $linked_ssh -eq 1 ]]; then
    echo "Linked dotfile packages: ssh"
  else
    echo "No dotfile packages to link."
  fi
  exit 0
fi
for package in "${selected[@]}"; do
  # Avoid Stow folding the shared .config into the repo.
  if [[ -d "$root/stow/$package/.config" ]]; then mkdir -p "$HOME/.config"; fi
  if [[ $package == zsh ]]; then
    mkdir -p "$HOME/.config/zsh"
    local_env="$HOME/.config/zsh/env.local.zsh"
    if [[ ! -e $local_env && ! -L $local_env ]]; then
      cp "$root/stow/zsh/.config/zsh/env.local.zsh.example" "$local_env"
    fi
  fi
done
stow --dir="$root/stow" --target="$HOME" --restow "${selected[@]}"
if [[ $linked_ssh -eq 1 ]]; then selected+=(ssh); fi
printf 'Linked dotfile packages: %s\n' "${selected[*]}"
