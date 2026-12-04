#!/usr/bin/env bash
# Drift check: list Homebrew packages/casks installed on this machine but NOT
# tracked in any Brewfile. READ-ONLY — it
# never uninstalls anything. Complements `make add`.
#
#   make check

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BREW="$(command -v brew || true)"; [[ -x "$BREW" ]] || BREW=/opt/homebrew/bin/brew

tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
for f in host shell apps platform local; do
  [[ -f "$REPO_ROOT/brew/Brewfile.$f" ]] && cat "$REPO_ROOT/brew/Brewfile.$f" >> "$tmp"
done

echo "Installed but NOT in any Brewfile:"
echo "(record one with:  make add NAME=<pkg> [TO=apps])"
echo
# `cleanup` without --force is a dry run: it only PRINTS what is untracked.
"$BREW" bundle cleanup --file="$tmp" || true
