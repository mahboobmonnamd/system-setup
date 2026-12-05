#!/usr/bin/env bash
# Read-only inventory; never start engines, fetch repositories or delete data.
set -u
root="$HOME/Developer"
echo "==> Filesystem capacity"
df -h "$HOME"
echo "==> Development storage (allocated size, one level)"
if [[ -d "$root" ]]; then du -h -d 1 "$root" | sort -h; fi
echo "==> Guest storage"
if [[ -d "$HOME/.devbox" ]]; then du -h -d 1 "$HOME/.devbox" | sort -h; fi
echo "==> Host worktrees (top-level projects)"
if [[ -d "$root" ]]; then
  for repo in "$root"/*; do
    [[ -d "$repo/.git" || -f "$repo/.git" ]] || continue
    printf '\n%s\n' "$repo"
    git -C "$repo" worktree list --porcelain || echo "Unable to read worktrees"
  done
fi
echo "==> Memory pressure"
if command -v memory_pressure >/dev/null; then memory_pressure; fi
echo "==> Guest status"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -x "$here/devctl" ]]; then "$here/devctl" status || echo "Guest status unavailable"; fi
echo "==> Host container storage"
# Do not contact a remote Docker context or wake a stopped engine.
echo "For a running local OrbStack engine, inspect its UI or run docker system df manually."
echo "Inside a running qualified guest: guest-workspace list; podman system df"
echo "For installed package updates: brew outdated (may contact repositories)."
echo "No data deleted. Review unpushed commits, untracked files and volumes before cleanup."
