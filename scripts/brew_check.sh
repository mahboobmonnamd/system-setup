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

[[ -x "$BREW" ]] || { echo "brew not found" >&2; exit 1; }

manifest="$(mktemp)"; report="$(mktemp)"; trap 'rm -f "$manifest" "$report"' EXIT
for f in host shell dev vm utm "$PROFILE" local; do
  source="$REPO_ROOT/brew/Brewfile.$f"
  [[ $f == local && ! -e $source ]] && continue
  # A missing manifest would report every package in it as untracked.
  cat "$source" >> "$manifest"
  echo >> "$manifest"
done

echo "Installed but NOT tracked for a $PROFILE machine:"
echo "(record one with:  make add NAME=<pkg> [TO=$PROFILE])"
echo
# Without --force, `cleanup` asks before uninstalling when it has a terminal.
# Closed input and piped output leave it no way to ask. It exits 1 both for
# drift and for errors; only a drift listing makes that a successful check.
status=0
export HOMEBREW_NO_AUTO_UPDATE=1
"$BREW" bundle cleanup --file="$manifest" </dev/null | tee "$report" || status=$?
if (( status != 0 )) && ! { (( status == 1 )) && grep -qE '^Would (uninstall|untap)' "$report"; }; then
  echo "The drift check did not complete (brew exit $status). Nothing was removed." >&2
  exit "$status"
fi
