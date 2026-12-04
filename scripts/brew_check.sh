#!/usr/bin/env bash
# Drift check: list Homebrew packages/casks installed on this machine but NOT
# tracked for this kind of machine. READ-ONLY — it never uninstalls anything.
# Complements `make add`.
#
#   make check PROFILE=work
#   make check PROFILE=personal

set -euo pipefail

PROFILE="${PROFILE:-}"
if [[ $PROFILE != work && $PROFILE != personal ]]; then
  echo "Say which machine this is: make check PROFILE=work (or PROFILE=personal)" >&2
  exit 2
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BREW="$(command -v brew || true)"; [[ -x "$BREW" ]] || BREW=/opt/homebrew/bin/brew

tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
for f in host shell "$PROFILE" local; do
  [[ -f "$REPO_ROOT/brew/Brewfile.$f" ]] && cat "$REPO_ROOT/brew/Brewfile.$f" >> "$tmp"
done

echo "Installed but NOT tracked for a $PROFILE machine:"
echo "(record one with:  make add NAME=<pkg> [TO=$PROFILE])"
echo
# `cleanup` without --force is a dry run: it only PRINTS what is untracked.
"$BREW" bundle cleanup --file="$tmp" || true
