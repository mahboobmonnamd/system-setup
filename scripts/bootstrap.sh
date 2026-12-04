#!/bin/bash -p
# Install the minimal Apple Silicon host, or opt in to the former host profile.
set -euo pipefail

legacy=false
if [[ $# == 1 && $1 == --legacy ]]; then
  legacy=true
elif [[ $# != 0 ]]; then
  echo "Usage: scripts/bootstrap.sh [--legacy]" >&2
  exit 2
fi

export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
BREW=/opt/homebrew/bin/brew

info() { printf '\n==> %s\n' "$*"; }

if [[ "$(uname -s)" != Darwin || "$(uname -m)" != arm64 || $EUID == 0 ]]; then
  echo "Run this setup as a non-root user on native Apple Silicon macOS." >&2
  exit 1
fi

info "Xcode Command Line Tools"
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install
  echo "Finish the CLT install dialog, then rerun this script." >&2
  exit 1
fi

info "Homebrew"
if [[ ! -x "$BREW" ]]; then
  installer_commit=fd85e9884c1263aa12486391775880304aedf65c
  installer_sha256=1a3e980f037257256f665a6dd3a67091d6f760e62459ea73c1bbd2e454c6530b
  installer_dir="$(/usr/bin/mktemp -d /private/tmp/system-setup-brew.XXXXXXXX)"
  trap '/bin/rm -rf -- "$installer_dir"' EXIT
  /usr/bin/curl --fail --silent --show-error --location \
    --proto '=https' --proto-redir '=https' --output "$installer_dir/install.sh" \
    "https://raw.githubusercontent.com/Homebrew/install/$installer_commit/install.sh"
  (cd "$installer_dir" && printf '%s  install.sh\n' "$installer_sha256" | /usr/bin/shasum -a 256 -c)
  /bin/bash -p "$installer_dir/install.sh"
fi
if [[ ! -x "$BREW" ]]; then
  echo "Could not find native Homebrew at $BREW after installation." >&2
  exit 1
fi

if [[ $legacy == false ]]; then
  info "Lima"
  "$BREW" bundle --file="$REPO_ROOT/brew/Brewfile.host"
  echo "Host bootstrap finished. Run ./scripts/devctl up to create and provision the guest."
  exit 0
fi

PROFILE="${PROFILE:-personal}"
if [[ $PROFILE != personal && $PROFILE != work ]]; then
  echo "Legacy PROFILE must be personal or work." >&2
  exit 2
fi
eval "$("$BREW" shellenv)"
BREW_PREFIX="$(brew --prefix)"

info "Packages (base + $PROFILE)"
make -C "$REPO_ROOT" legacy-brew PROFILE="$PROFILE"

info "Dotfiles"
# Machine-local zsh overrides (gitignored) — seed from example before stow.
mkdir -p "$HOME/.config/zsh"
if [[ ! -f "$HOME/.config/zsh/env.local.zsh" ]]; then
  cp "$REPO_ROOT/stow/zsh/.config/zsh/env.local.zsh.example" \
    "$HOME/.config/zsh/env.local.zsh"
  info "Created ~/.config/zsh/env.local.zsh (edit for secrets / machine overrides)"
fi
make -C "$REPO_ROOT" stow
# SSH Include ~/.ssh/config.local — create empty file so missing Include never fails
# on older OpenSSH; put machine-local hosts here (gitignored in the stow tree).
[[ -f "$HOME/.ssh/config.local" ]] || touch "$HOME/.ssh/config.local"

info "Herdr plugins (Ctrl-h/j/k/l ↔ nvim, same as vim-tmux-navigator)"
make -C "$REPO_ROOT" herdr-plugins || true

info "Language runtimes"
mise use -g node@lts go@latest
rustup show active-toolchain 2>/dev/null | grep -q stable || rustup default stable

info "Docker CLI plugins (compose/buildx) via brew"
mkdir -p "$HOME/.docker"
DOCKER_PLUGINS="$BREW_PREFIX/lib/docker/cli-plugins"
if [[ -f "$HOME/.docker/config.json" ]]; then
  jq --arg dir "$DOCKER_PLUGINS" '.cliPluginsExtraDirs = [$dir]' \
    "$HOME/.docker/config.json" > "$HOME/.docker/config.json.tmp" \
    && mv "$HOME/.docker/config.json.tmp" "$HOME/.docker/config.json"
else
  printf '{\n  "cliPluginsExtraDirs": ["%s"]\n}\n' "$DOCKER_PLUGINS" \
    > "$HOME/.docker/config.json"
fi

info "Neovim plugins (headless first run)"
nvim --headless "+Lazy! sync" +qa || true

info "Shell history import into atuin"
atuin import auto || true

if [[ "$PROFILE" == "work" ]]; then
  CONTAINER_HINT="  colima start                           # work OSS container VM (when you need docker)"
else
  CONTAINER_HINT="  open -a OrbStack                       # personal PDP runtime (ADR-105); or: orbctl start"
fi

cat <<EOF

Done. Remaining (interactive, run yourself):
  ./scripts/git_setup.sh --all           # ssh keys + git identities (or list profiles)
  make macos                             # macOS defaults (log out/in after)
  make touchid                           # Touch ID for sudo
${CONTAINER_HINT}
  gh auth login                          # then optionally: gh extension install dlvhdr/gh-dash
Open Ghostty — everything is themed and ready.
EOF
