#!/usr/bin/env bash
# Run inside a dedicated repository VM as agent. Explicit cleanup only.
set -euo pipefail
[[ "$(uname -s)" == Linux && "$(id -un)" == agent ]] || { echo "Guest agent only" >&2; exit 1; }
action=${1:-list}
repo=${2:-}
task=${3:-}
valid() { [[ "$1" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}$ ]]; }
valid "$repo" || { echo "Specify repository directory name" >&2; exit 2; }
src="/workspace/repositories/$repo"
[[ -d "$src/.git" && ! -L "$src" ]] || exit 1
case "$action" in
 list) git -C "$src" worktree list --porcelain; exit ;;
 add|inspect) valid "$task" || exit 2 ;;
 *) echo "usage: workspace.sh {list|add|inspect} repo [task]" >&2; exit 2 ;;
esac
parent="/workspace/worktrees/$repo"
dest="$parent/$task"
mkdir -p "$parent"
[[ ! -L "$parent" && ! -L "$dest" ]] || exit 1
case "$action" in
 add)
   git -C "$src" worktree add -b "task/$task" "$dest" HEAD
   mkdir -p "/workspace/builds/$repo/$task"
   printf 'Worktree: %s\nCARGO_TARGET_DIR=%s\n' "$dest" "/workspace/builds/$repo/$task"
   ;;
 inspect)
   git -C "$dest" status --short --untracked-files=all
   git -C "$dest" branch -vv
   git -C "$dest" stash list
   git -C "$dest" log --oneline HEAD --not --remotes
   echo "Inspection only: check remote freshness, PR merge and running processes before git worktree remove."
   ;;
esac
