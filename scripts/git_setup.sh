#!/usr/bin/env bash
# Bootstrap git identities (personal / work).
#   ./scripts/git_setup.sh                    # personal only
#   ./scripts/git_setup.sh personal work      # several at once
#   ./scripts/git_setup.sh --all              # both
#   ./scripts/git_setup.sh --check [profile]  # read-only; exit 0 verified, 1 not effective, 3 not set up
#
#   ./scripts/git_setup.sh --edit [profile]  # explicitly change saved identity
#   ./scripts/git_setup.sh --register [profile] # optional GitHub registration
#
# Normal setup is local-only: reuse complete profiles, repair missing settings,
# and generate a key only if neither key file exists. Registration is separate
# and requires explicit consent for upload, clipboard and browser operations.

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

check_one() (
  local profile="$1" identity="$LIVE_DIR/identity-${1}.gitconfig" key="$HOME/.ssh/id_ed25519_${1}"
  local scratch expected_email expected_name problem="" value var
  # Git hooks and developer shells may export repository-local variables.
  # Isolate the throwaway repository from the caller's actual repository.
  while IFS= read -r var; do unset "$var"; done < <(git rev-parse --local-env-vars)
  if [[ -L "$HOME/.ssh" || -L "$HOME/.config" || -L "$LIVE_DIR" ||
        -L "$identity" || -L "$LIVE_DIR/allowed_signers" || -L "$key" || -L "$key.pub" ]]; then
    warn "Review symlinked Git identity or SSH key paths; private files must remain local."
    return 1
  fi
  if [[ ! -f "$identity" ]]; then
    warn "$profile identity not set up yet: bash scripts/git_setup.sh $profile"
    return 3
  fi
  scratch="$(mktemp -d)" || return 1
  trap 'rm -rf "$scratch"' EXIT
  if ! git -C "$scratch" init -q 2>/dev/null ||
     ! git -C "$scratch" remote add origin "git@$(host_alias "$profile"):owner/repo.git"; then
    warn "Could not initialize an isolated Git verification repository."
    return 1
  fi
  expected_email="$(git config -f "$identity" user.email 2>/dev/null || true)"
  [[ -n "$expected_email" && "$(git -C "$scratch" config user.email 2>/dev/null)" == "$expected_email" ]] \
    || problem="identity is not active (is the Git config linked? make configure CONFIGS=git)"
  expected_name="$(git config -f "$identity" user.name 2>/dev/null || true)"
  [[ -n "$expected_name" && "$expected_name" != "Your Name" &&
      "$(git -C "$scratch" config user.name 2>/dev/null)" == "$expected_name" ]] || problem="${problem:-identity name is not active}"
  [[ "$expected_email" != "you@personal.example" && "$expected_email" != "you@work.example" ]] || problem="${problem:-placeholder email}"
  [[ "$(git -C "$scratch" config commit.gpgsign 2>/dev/null)" == true ]] || problem="${problem:-commit signing is off}"
  [[ "$(git -C "$scratch" config gpg.format 2>/dev/null)" == ssh ]] || problem="${problem:-gpg.format is not ssh}"
  value="$(git -C "$scratch" config user.signingkey 2>/dev/null)"
  [[ "$value" == "$key.pub" && -f "$key.pub" && -f "$key" ]] || problem="${problem:-signing key $key missing or not selected}"
  value="$(git -C "$scratch" config --type=path gpg.ssh.allowedSignersFile 2>/dev/null)"
  { [[ -n "$value" && -f "$value" ]] && grep -qF "$(command cat "$key.pub" 2>/dev/null || echo __none__)" "$value"; } \
    || problem="${problem:-signing key is not in allowed_signers}"
  value="$(git -C "$scratch" config core.sshCommand 2>/dev/null)"
  [[ "$value" == "ssh -i \"$key\" -o IdentitiesOnly=yes" ]] || problem="${problem:-core.sshCommand does not select the expected identity}"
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
)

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

# No side effect is allowed on an empty answer, EOF or a decline.
confirm() {
  local prompt="$1" reply
  printf '%s [y/N] ' "$prompt" >&2
  IFS= read -r reply || return 1
  [[ "$reply" == [Yy] || "$reply" == [Yy][Ee][Ss] ]]
}

# Query the signed-in account only during explicit registration. Compare the
# key algorithm and blob, not its comment. Never assume an unreadable list is empty.
github_add_keys() {
  local profile="$1" key="$2" login type endpoint listed material out
  local -a pending=()
  local count=0
  command -v gh >/dev/null || return 1
  gh auth status --hostname github.com >/dev/null 2>&1 || return 1
  login="$(gh api user --hostname github.com --jq .login 2>/dev/null)" || return 1
  [[ -n $login ]] || return 1
  material="$(awk 'NR==1 && NF>=2 {print $1 " " $2}' "$key.pub")"
  [[ -n "$material" ]] || return 1
  for type in authentication signing; do
    case "$type" in
      authentication) endpoint=user/keys ;;
      signing) endpoint=user/ssh_signing_keys ;;
    esac
    if listed="$(gh api "$endpoint" --hostname github.com --paginate --jq '.[].key' 2>/dev/null)"; then
      if awk '{print $1 " " $2}' <<< "$listed" | grep -Fx "$material" >/dev/null; then
        ok "$type key already registered on GitHub account $login"
        continue
      fi
    else
      warn "Could not verify $type registration on GitHub account $login; status unknown."
    fi
    pending+=("$type")
    count=$((count + 1))
  done
  [[ $count -gt 0 ]] || return 0
  confirm "Add pending $profile key types (${pending[*]}) to GitHub account $login with gh?" || return 1
  for type in "${pending[@]}"; do
    if out="$(GH_HOST=github.com gh ssh-key add "${key}.pub" --title "$profile $(hostname -s)" --type "$type" 2>&1)"; then
      ok "$type key registered on GitHub account $login"
    else
      warn "gh could not add the $type key to $login: ${out:-unknown error} (another account may have it; permission: gh auth refresh -h github.com -s admin:public_key,admin:ssh_signing_key)"
      return 1
    fi
  done
}

register_one() {
  local profile="$1" key="$HOME/.ssh/id_ed25519_${1}"
  check_one "$profile" || return 1
  if github_add_keys "$profile" "$key"; then
    return 0
  fi
  info "Remote registration incomplete or unverified. Review existing authentication and signing keys in the intended $profile GitHub account:"
  info "https://github.com/settings/keys"
  info "Public key: $key.pub (never upload the private key)"
  if command -v pbcopy >/dev/null && confirm "Copy the public key to the clipboard?"; then
    pbcopy < "${key}.pub" && ok "copied public key to clipboard"
  fi
  if command -v open >/dev/null && confirm "Open GitHub SSH key settings in the browser?"; then
    open "https://github.com/settings/keys" || warn "could not open GitHub settings"
  fi
  info "Verify GitHub access with: ssh -T git@$(host_alias "$profile")"
  return 1 # remote registration remains incomplete or unverified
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
  local edit="${2:-0}" generated=0

  # Check before touching the home directory or starting any agent.
  if [[ "$edit" == 0 ]] && check_one "$profile" >/dev/null 2>&1; then
    ok "$profile Git identity already configured; existing key retained. Remote registration unchanged."
    return 0
  fi
  need git ssh-keygen ssh make || { warn "Run make setup or make install first."; return 1; }
  if [[ -n "${CONFIGS// /}" ]]; then need stow || { warn "Run make install to get GNU Stow."; return 1; }; fi

  info "Profile: $profile"

  # Refuse unexpected links/incomplete pairs before asking for identity or
  # writing any files. The curated SSH config link itself is supported.
  if [[ -L "$HOME/.ssh" || -L "$HOME/.config" || -L "$LIVE_DIR" ||
        -L "$identity" || -L "$LIVE_DIR/allowed_signers" ]]; then
    warn "Review symlinked Git identity or SSH paths; private files must remain local."
    return 1
  fi
  if [[ -L "$key" || -L "$key.pub" || ( -e "$key" && ! -f "$key" ) ||
        ( -e "$key.pub" && ! -f "$key.pub" ) || ( -e "$key" && ! -e "$key.pub" ) ||
        ( ! -e "$key" && -e "$key.pub" ) ]]; then
    warn "Incomplete or symlinked SSH key pair; review locally. No key overwritten."
    return 1
  fi

  # Use only this profile's saved identity. A global/personal identity is
  # not evidence of the intended work identity (and vice versa).
  local name="" email=""
  if [[ -f "$identity" ]]; then
    name="$(git config -f "$identity" user.name 2>/dev/null || true)"
    email="$(git config -f "$identity" user.email 2>/dev/null || true)"
  fi
  [[ "$name" != "Your Name" ]] || name=""
  case "$email" in you@personal.example|you@work.example) email="" ;; esac
  if [[ "$edit" == 1 || -z "$name" || -z "$email" ]]; then
    while true; do
      if [[ "$edit" == 1 || -z "$name" ]]; then
        name="$(ask "Name for $profile" "$name")" || return 1
      fi
      if [[ "$edit" == 1 || -z "$email" ]]; then
        email="$(ask "Email for $profile" "$email")" || return 1
      fi
      printf '\n  name:  %s\n  email: %s\n' "$name" "$email" >&2
      local yn
      printf 'Correct? [Y/n] ' >&2
      IFS= read -r yn || return 1
      [[ -z "$yn" || "$yn" == [Yy]* ]] && break
      edit=1
    done
  else
    ok "reusing saved $profile Git name and email"
  fi

  if ! (umask 077; mkdir -p "$HOME/.ssh") || ! chmod 700 "$HOME/.ssh"; then
    warn "cannot prepare $HOME/.ssh"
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
    generated=1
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
  if ! grep -Fxq "$email $(command cat "${key}.pub")" "$signers" 2>/dev/null; then
    printf '%s %s\n' "$email" "$(command cat "${key}.pub")" >> "$signers" || return 1
    ok "registered key in allowed_signers"
  fi

  # 3c. Prove it all works before asking you to register anything.
  check_one "$profile" || return 1

  # An existing key may already be loaded; never re-add it or prompt for
  # its passphrase during repair. Only use the current agent for a new key.
  if [[ "$generated" == 1 && -n "${SSH_AUTH_SOCK:-}" ]]; then
    ssh-add --apple-use-keychain "$key" 2>/dev/null || warn "couldn't add $key to agent"
  fi
  info "Local identity ready. Existing remote registrations were not changed."
  info "Optional GitHub registration: bash scripts/git_setup.sh --register $profile"
  info "Verify GitHub access with: ssh -T git@$(host_alias "$profile")"
}

main() {
  local -a profiles
  local mode=setup edit=0 p item
  case "${1:-}" in
    --check) mode=check; shift ;;
    --register) mode=register; shift ;;
    --edit) edit=1; shift ;;
  esac
  if [[ "${1:-}" == "--all" ]]; then
    [[ $# == 1 ]] || { warn "--all cannot be combined with profile names"; return 2; }
    profiles=("${ALL_PROFILES[@]}")
  elif [[ $# -gt 0 ]]; then profiles=("$@")
  else profiles=(personal); fi

  for p in "${profiles[@]}"; do
    [[ $p == personal || $p == work ]] || { warn "unsupported Git profile: $p (choose personal or work)"; return 2; }
  done
  for item in $CONFIGS; do
    [[ $item == git || $item == ssh ]] || { warn "unsupported GIT_SETUP_CONFIGS entry: $item"; return 2; }
  done
  need git ssh || return 1
  if [[ "$mode" == check ]]; then
    local rc=0 code
    for p in "${profiles[@]}"; do
      check_one "$p"; code=$?
      if (( code == 1 )); then rc=1; elif (( code == 3 && rc == 0 )); then rc=3; fi
    done
    return "$rc"
  fi
  for p in "${profiles[@]}"; do
    if [[ "$mode" == register ]]; then
      register_one "$p" || return 1
    else
      setup_one "$p" "$edit" || return 1
    fi
  done
  if [[ "$mode" == setup ]]; then
    echo
    ok "Local Git identity configured. Verify the actual repository with git whoami and GitHub access with ssh -T; remote registration is not verified."
  fi
}

main "$@"
