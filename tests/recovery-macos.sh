#!/bin/bash
# Exercise a real encrypted offline restore with synthetic, unpushed work.
set -euo pipefail
[[ $(uname -s) == Darwin ]] || { echo "requires macOS hdiutil and ditto" >&2; exit 1; }
umask 077
tmp=$(mktemp -d "${TMPDIR:-/tmp}/reset-recovery.XXXXXXXX")
mnt="$tmp/mount"
mkdir "$mnt" "$tmp/source" "$tmp/templates"
# Use an isolated Git identity and template, including on previously configured Macs.
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TEMPLATE_DIR="$tmp/templates"
export GIT_AUTHOR_NAME=Rehearsal GIT_AUTHOR_EMAIL=test@example.invalid
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
cleanup() {
  if [[ $(stat -f %d "$mnt") != "$(stat -f %d "$tmp")" ]]; then
    hdiutil detach "$mnt" >/dev/null || return
  fi
  [[ $(stat -f %d "$mnt") == "$(stat -f %d "$tmp")" ]] || return
  rm -rf -- "$tmp"
}
trap cleanup EXIT
secret=$(openssl rand -hex 32)
git -C "$tmp/source" init -q main
git -C "$tmp/source/main" config core.hooksPath /dev/null
cd "$tmp/source/main"
printf 'base\n' > tracked
printf 'private.tmp\n' > .gitignore
git add .
git commit -qm baseline
git worktree add -qb task ../task
cd ../task
printf 'local commit\n' >> tracked
git commit -qam local
commit=$(git rev-parse HEAD)
printf 'stashed\n' > tracked
git stash push -qm saved
printf 'unfinished\n' >> tracked
printf 'unique\n' > untracked.txt
printf 'ignored-but-important\n' > private.tmp
ln -s tracked link
cd "$tmp"
# Read passphrase from stdin, never a command-line argument or an on-disk file.
printf '%s\n' "$secret" | hdiutil create -size 64m -fs APFS -volname restore-drill \
  -encryption AES-256 -stdinpass "$tmp/backup.dmg" >/dev/null
printf '%s\n' "$secret" | hdiutil attach -nobrowse -stdinpass -mountpoint "$mnt" "$tmp/backup.dmg" >/dev/null
ditto "$tmp/source" "$mnt/copy"
hdiutil detach "$mnt" >/dev/null
mv "$tmp/source" "$tmp/offline"
printf '%s\n' "$secret" | hdiutil attach -readonly -nobrowse -stdinpass -mountpoint "$mnt" "$tmp/backup.dmg" >/dev/null
ditto "$mnt/copy" "$tmp/restored"
hdiutil detach "$mnt" >/dev/null
unset secret
cd "$tmp/restored/main"
git worktree repair "$tmp/restored/task"
cd ../task
[[ $(git rev-parse HEAD) == "$commit" ]]
[[ $(git show 'stash@{0}:tracked') == stashed ]]
cmp tracked "$tmp/offline/task/tracked"
cmp private.tmp "$tmp/offline/task/private.tmp"
cmp untracked.txt "$tmp/offline/task/untracked.txt"
[[ -L link && $(readlink link) == tracked ]]
git fsck --full
echo "PASS encrypted cold restore, linked checkout, local commit, stash, tracked, untracked, ignored and symlink"
