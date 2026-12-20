#!/bin/bash
# Shared guard for optional Zsh setup. On macOS query the account record rather
# than $SHELL (which can be stale or inherited). Never change the login shell.
zsh_login_shell() {
  local record shell_path
  [[ $(uname -s) == Darwin ]] || return 0
  if ! record=$(dscl /Search -read "/Users/$(id -un)" UserShell 2>/dev/null); then
    echo "Login shell could not be verified; skipping Zsh setup." >&2
    return 1
  fi
  shell_path=${record#UserShell: }
  if [[ $shell_path != /*/zsh ]]; then
    echo "Login shell is not Zsh ($shell_path); skipping Zsh setup. Your login shell is unchanged."
    return 1
  fi
  echo "Login shell: $shell_path (Zsh)."
}
