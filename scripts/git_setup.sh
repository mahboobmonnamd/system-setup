#!/usr/bin/env bash
# Bootstrap git identities (personal / work).
#   ./scripts/git_setup.sh                    # personal only
#   ./scripts/git_setup.sh personal work      # several at once
#   ./scripts/git_setup.sh --all              # both
#   ./scripts/git_setup.sh --check [profile]  # read-only; exit 0 verified, 1 not effective, 3 not set up
#
# For each profile this, in order:
#   1. Asks for your name + email, shows them back, and lets you confirm/redo
#   2. Generates or reuses an ed25519 SSH key (labelled with the email)
#   3. Links the managed Git and SSH configuration with GNU Stow (your own ~/.ssh/config is kept)
#   4. Writes ~/.config/git/identity-<profile>.gitconfig (gitignored)
#   5. Adds the key to ssh-agent + Keychain, then adds it to GitHub with gh when you agree,
#      or prints and copies it and opens the GitHub page
#
# Safe to re-run: it detects existing values and lets you keep or change them.
# Nothing is skipped silently — the old "file exists so I'll jump to the
# passphrase" behavior is gone.

set -uo pipefail   # NOTE: no -e — we handle errors ourselves so a mistyped
                   # answer re-prompts instead of killing the whole script.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TEMPLATES="$REPO_ROOT/stow/git/.config/git"
LIVE_DIR="$HOME/.config/git"
ALL_PROFILES=(personal work)

info() { printf '\n\033[34m==>\033[0m %s\n' "$*"; }
ok()   { printf '\033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '\033[33m!\033[0m %s\n' "$*" >&2; }

host_alias() { case "$1" in personal) echo "github.com";; *) echo "github.com-$1";; esac; }

# Which Stow configurations this run may link and verify: "git ssh" by default.
# `make setup` passes only what the plan applies, so an excluded one is neither
# linked nor demanded.
CONFIGS="${GIT_SETUP_CONFIGS-git ssh}"
wants() { [[ " $CONFIGS " == *" $1 "* ]]; }

need() {
  local missing=0 tool
  for tool in "$@"; do
    command -v "$tool" >/dev/null 2>&1 || { warn "missing prerequisite: $tool"; missing=1; }
  done
  return "$missing"
}

# Verify the *effective* Git/SSH configuration in a throwaway repo cloned from this
# profile's host alias: identity, signing, signers file and SSH key selection.
# Needs only git and the linked config, not delta, Neovim or other tools.
# Returns 0 verified, 1 configured but not effective, 3 not set up yet.
# The Host entry a profile needs when your own ~/.ssh/config is kept.
host_block() {
  printf 'Host %s\n  HostName github.com\n  User git\n  IdentityFile ~/.ssh/id_ed25519_%s\n  IdentitiesOnly yes\n' \
    "$(host_alias "$1")" "$1"
}

check_one() {
  local profile="$1" identity="$LIVE_DIR/identity-${1}.gitconfig" key="$HOME/.ssh/id_ed25519_${1}"
  local scratch expected_email problem="" value
  if [[ ! -f "$identity" ]]; then
    warn "$profile identity not set up yet: bash scripts/git_setup.sh $profile"
    return 3
  fi
  scratch="$(mktemp -d)" || return 1
  git -C "$scratch" init -q 2>/dev/null
  git -C "$scratch" remote add origin "git@$(host_alias "$profile"):owner/repo.git"
  expected_email="$(git config -f "$identity" user.email 2>/dev/null || true)"
  [[ -n "$expected_email" && "$(git -C "$scratch" config user.email 2>/dev/null)" == "$expected_email" ]] \
    || problem="identity is not active (is the Git config linked? make configure CONFIGS=git)"
  [[ -n "$(git -C "$scratch" config user.name 2>/dev/null)" ]] || problem="${problem:-no user.name}"
  [[ "$(git -C "$scratch" config commit.gpgsign 2>/dev/null)" == true ]] || problem="${problem:-commit signing is off}"
  [[ "$(git -C "$scratch" config gpg.format 2>/dev/null)" == ssh ]] || problem="${problem:-gpg.format is not ssh}"
  value="$(git -C "$scratch" config user.signingkey 2>/dev/null)"
  [[ "$value" == "$key.pub" && -f "$key.pub" && -f "$key" ]] || problem="${problem:-signing key $key missing or not selected}"
  value="$(git -C "$scratch" config --type=path gpg.ssh.allowedSignersFile 2>/dev/null)"
  { [[ -n "$value" && -f "$value" ]] && grep -qF "$(command cat "$key.pub" 2>/dev/null || echo __none__)" "$value"; } \
    || problem="${problem:-signing key is not in allowed_signers}"
  value="$(git -C "$scratch" config core.sshCommand 2>/dev/null)"
  [[ "$value" == "ssh -i \"$key\" -o IdentitiesOnly=yes" ]] || problem="${problem:-core.sshCommand does not select the expected identity}"
  rm -rf "$scratch"
  # The work alias exists only through SSH config, so it is always checked. Personal repos select
  # the key through core.sshCommand; their SSH config is checked whenever SSH configuration was requested.
  if [[ -z "$problem" ]] && { [[ $profile != personal ]] || wants ssh; }; then
    local effective ids
    effective="$(ssh -F "$HOME/.ssh/config" -G "$(host_alias "$profile")" 2>/dev/null)" || effective=""
    ids="$(awk 'tolower($1)=="identityfile"{sub(/^[^ ]+ /, ""); print}' <<< "$effective")"
    # ssh -G may return the literal tilde path; do not expand it here.
    # shellcheck disable=SC2088
    [[ ( "$ids" == "$key" || "$ids" == "~/.ssh/id_ed25519_${profile}" ) &&
       $'\n'"$effective"$'\n' == *$'\nhostname github.com\n'* &&
       $'\n'"$effective"$'\n' == *$'\nuser git\n'* &&
       $'\n'"$effective"$'\n' == *$'\nidentitiesonly yes\n'* ]] \
      || problem="SSH config does not select $key for $(host_alias "$profile") (make configure CONFIGS=ssh)"
  fi
  if [[ -n "$problem" ]]; then
    warn "$profile: $problem"
    return 1
  fi
  ok "$profile identity verified: $expected_email (signing on, key $(basename "$key"))"
}

# Read a required, non-empty value. $1 = prompt, $2 = current value (may be
# empty/placeholder). Pressing Enter keeps the current value if one exists.
ask() {
  local prompt="$1" current="$2" reply
  while true; do
    if [[ -n "$current" && "$current" != "Your Name" && "$current" != *".example" ]]; then
      printf '%s [%s]: ' "$prompt" "$current" >&2
      IFS= read -r reply || return 1
      reply="${reply:-$current}"
    else
      printf '%s: ' "$prompt" >&2
      IFS= read -r reply || return 1
    fi
    [[ -n "$reply" ]] && { printf '%s' "$reply"; return 0; }
    warn "cannot be empty — try again"
  done
}

# Add the public key with the GitHub CLI when it is signed in and the person agrees.
# The account is named first: on a work profile gh may be signed in to a personal account.
github_add_keys() {
  local profile="$1" key="$2" login reply type out hint="[Y/n]"
  command -v gh >/dev/null || return 1
  gh auth status --hostname github.com >/dev/null 2>&1 || return 1
  login="$(gh api user --jq .login 2>/dev/null)" || return 1
  [[ -n $login ]] || return 1
  [[ $profile == personal ]] || hint="[y/N]"   # a work key goes to the work account: ask, default no
  printf 'Add this %s key to GitHub account %s with gh? %s ' "$profile" "$login" "$hint" >&2
  IFS= read -r reply || return 1
  if [[ -z $reply ]]; then [[ $hint == "[Y/n]" ]] || return 1; else [[ $reply == [Yy]* ]] || return 1; fi
  for type in authentication signing; do
    if out="$(gh ssh-key add "${key}.pub" --title "$profile $(hostname -s)" --type "$type" 2>&1)"; then
      continue
    else
      # gh treats a key already on this account as success, so "already in use" means another account has it.
      warn "gh could not add the $type key to $login: ${out:-unknown error} (another account may have it; permission: gh auth refresh -h github.com -s admin:public_key,admin:ssh_signing_key)"
      return 1
    fi
  done
}

setup_one() {
  local profile="$1"
  if [[ "$profile" != personal && "$profile" != work ]]; then
    warn "unsupported Git profile: $profile (choose personal or work)"
    return 2
  fi
  local key="$HOME/.ssh/id_ed25519_${profile}"
  local identity="$LIVE_DIR/identity-${profile}.gitconfig"
  local template="$TEMPLATES/identity-${profile}.gitconfig.example"

  info "Profile: $profile"

  # A clean home has no ~/.ssh yet; ssh-keygen will not create it.
  if [[ -L "$HOME/.ssh" ]]; then
    warn "Review symlinked ~/.ssh before configuring Git."
    return 1
  fi
  if ! (umask 077; mkdir -p "$HOME/.ssh") || ! chmod 700 "$HOME/.ssh"; then
    warn "cannot prepare $HOME/.ssh"
    return 1
  fi

  # 1. Name + email (first, so the key can carry the email as its label), with confirmation loop.
  local cur_name="" cur_email=""
  if [[ -f "$identity" ]]; then
    cur_name="$(git config -f "$identity" user.name 2>/dev/null || true)"
    cur_email="$(git config -f "$identity" user.email 2>/dev/null || true)"
  fi
  local name email
  while true; do
    name="$(ask "Name for $profile"  "$cur_name")" || return 1
    email="$(ask "Email for $profile" "$cur_email")" || return 1
    printf '\n  name:  %s\n  email: %s\n' "$name" "$email" >&2
    printf 'Correct? [Y/n] ' >&2; local yn; IFS= read -r yn || return 1
    [[ -z "$yn" || "$yn" == [Yy]* ]] && break
    cur_name="$name"; cur_email="$email"   # keep as editable defaults, retry
  done

  # 2. SSH key; the passphrase prompt is its own step.
  if [[ -L "$key" || -L "$key.pub" || ( -e "$key" && ! -f "$key" ) ||
        ( -e "$key.pub" && ! -f "$key.pub" ) || ( -e "$key" && ! -e "$key.pub" ) ||
        ( ! -e "$key" && -e "$key.pub" ) ]]; then
    warn "Incomplete or symlinked SSH key pair; review locally. No key overwritten."
    return 1
  fi
  if [[ -f "$key" ]]; then
    ok "ssh key exists: $key (keeping it)"
  else
    info "Generating SSH key (you'll be asked for a passphrase — can be blank):"
    if ! ssh-keygen -t ed25519 -C "$email" -f "$key"; then
      warn "key generation failed/cancelled for $profile — skipping this profile"
      return 1
    fi
    ok "generated $key"
  fi

  # The Git config loads the identity files and the SSH config selects the key;
  # link both before writing anything that depends on them.
  # Never adopt or overwrite a user's file. A requested configuration failure
  # is an incomplete setup, even when Git's explicit SSH command could work.
  local item
  for item in $CONFIGS; do
    if ! make -C "$REPO_ROOT" stow PACKAGES="$item"; then
      if [[ $item == ssh ]]; then
        warn "Your ~/.ssh/config is kept. Review docs/install.md before rerunning setup."
        host_block "$profile" >&2
      else
        warn "Git config setup failed for $profile; review docs/install.md and rerun."
      fi
      return 1
    fi
  done

  # 3. Write the identity file (from the tracked template, then fill in).
  if [[ -L "$HOME/.config" || -L "$LIVE_DIR" || -L "$identity" || -L "$LIVE_DIR/allowed_signers" ]]; then
    warn "Review symlinked Git identity paths; private files must remain local."
    return 1
  fi
  umask 077
  mkdir -p "$LIVE_DIR" || return 1
  [[ -f "$identity" ]] || cp "$template" "$identity" || return 1
  git config -f "$identity" user.name  "$name" || return 1
  git config -f "$identity" user.email "$email" || return 1
  git config -f "$identity" user.signingkey "$key.pub" || return 1
  git config -f "$identity" core.sshCommand "ssh -i \"$key\" -o IdentitiesOnly=yes" || return 1
  git config -f "$identity" commit.gpgsign true || return 1
  git config -f "$identity" tag.gpgsign true || return 1
  ok "wrote $identity"

  # 3b. allowed_signers: lets `git log --show-signature` verify locally.
  local signers="$LIVE_DIR/allowed_signers"
  touch "$signers" || return 1
  if ! grep -qF "$(command cat "${key}.pub")" "$signers" 2>/dev/null; then
    printf '%s %s\n' "$email" "$(command cat "${key}.pub")" >> "$signers" || return 1
    ok "registered key in allowed_signers"
  fi

  # 3c. Prove it all works before asking you to register anything.
  check_one "$profile" || return 1

  # 4. Agent + Keychain, then show the public key to register on GitHub.
  ssh-add --apple-use-keychain "$key" 2>/dev/null || warn "couldn't add $key to agent"
  if github_add_keys "$profile" "$key"; then
    ok "public key added to GitHub as an Authentication and a Signing key"
  else
    info "On GitHub ($profile account) add this public key TWICE at"
    info "https://github.com/settings/ssh/new — once as an 'Authentication Key'"
    info "and once as a 'Signing Key' (so commits show Verified):"
    cat "${key}.pub"
    command -v pbcopy >/dev/null && { pbcopy < "${key}.pub"; ok "copied to clipboard"; }
    # Open the page only for a person at the terminal, never in automation.
    if [[ -t 0 ]] && command -v open >/dev/null; then
      open "https://github.com/settings/ssh/new" 2>/dev/null || true
    fi
  fi
  info "Clone $profile repos with:  git clone git@$(host_alias "$profile"):OWNER/REPO.git"
  info "After registering the public key, verify SSH with: ssh -T git@$(host_alias "$profile")"
}

main() {
  local -a profiles
  if [[ "${1:-}" == "--check" ]]; then
    shift
    local rc=0 c code
    for c in "${@:-personal}"; do
      check_one "$c"; code=$?
      if (( code == 1 )); then rc=1; elif (( code == 3 && rc == 0 )); then rc=3; fi
    done
    return "$rc"
  fi
  if [[ "${1:-}" == "--all" ]]; then profiles=("${ALL_PROFILES[@]}")
  elif [[ $# -gt 0 ]]; then profiles=("$@")
  else profiles=(personal); fi

  need git ssh-keygen ssh make || { warn "Run make setup or make install first."; return 1; }
  if [[ -n "${CONFIGS// /}" ]]; then need stow || { warn "Run make install to get GNU Stow."; return 1; }; fi
  local item
  for item in $CONFIGS; do
    [[ $item == git || $item == ssh ]] || { warn "unsupported GIT_SETUP_CONFIGS entry: $item"; return 2; }
  done
  eval "$(ssh-agent -s)" >/dev/null 2>&1 || true
  local p
  for p in "${profiles[@]}"; do
    if ! setup_one "$p"; then return 1; fi
  done
  echo
  ok "Local Git identity configured. Verify the actual repository with git whoami and GitHub access with ssh -T; remote registration is not verified."
}

main "$@"
