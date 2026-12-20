#!/bin/bash
# Install a reviewed fzf-git.sh revision explicitly, never during shell startup.
set -euo pipefail
# shellcheck source=scripts/login_shell.sh
source "$(dirname "${BASH_SOURCE[0]}")/login_shell.sh"
if ! zsh_login_shell; then exit 0; fi
umask 077
revision=57ef995e245923ae05721e876c42100a1896ad6c
expected=a2b1502d169fefca863b51c419bfdc8d45683a8815b2c3fa1885ace0a2e173be
store="${XDG_DATA_HOME:-$HOME/.local/share}/system-setup"
target="$store/fzf-git.sh"
mkdir -p "$store"
if [[ -f $target ]] && [[ $(shasum -a 256 "$target" | awk '{print $1}') == "$expected" ]]; then
  exit 0
fi
scratch=$(mktemp "$store/.fzf-git.XXXXXXXX")
trap 'rm -f -- "$scratch"' EXIT
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  --output "$scratch" "https://raw.githubusercontent.com/junegunn/fzf-git.sh/$revision/fzf-git.sh"
actual=$(shasum -a 256 "$scratch" | awk '{print $1}')
if [[ $actual != "$expected" ]]; then
  printf '%s\n' 'fzf-git checksum mismatch; existing installation preserved.' >&2
  exit 1
fi
chmod 0644 "$scratch"
mv -f -- "$scratch" "$target"
printf '%s\n' "Installed fzf-git.sh ($revision)"
