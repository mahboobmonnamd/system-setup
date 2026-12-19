#!/bin/bash -p
# Install the core Apple Silicon host shared by every development mode.
set -euo pipefail

prerequisites_only=0
if [[ $# == 1 && $1 == --prerequisites-only ]]; then
  prerequisites_only=1
elif [[ $# != 0 ]]; then
  echo "Usage: scripts/bootstrap.sh [--prerequisites-only]" >&2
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

if (( prerequisites_only )); then
  info "Native prerequisites ready (no host applications installed)."
  exit 0
fi

info "Host packages"
"$BREW" bundle --file="$REPO_ROOT/brew/Brewfile.host"
echo "Core host finished. Next: make dotfiles, make dev and make work or make personal."
echo "Agents: make vm && ./scripts/devctl up where local VMs are allowed; otherwise see docs/development-modes.md."
