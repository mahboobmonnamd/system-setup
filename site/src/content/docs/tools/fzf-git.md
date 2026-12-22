---
title: "fzf-git shortcut sheet"
sidebar:
  order: 4
---

On macOS, inside a Git repository, type a command followed by a space. Press Ctrl+G, release it, then press the letter below. Search and preview, press Enter to insert the selection, review the command, then press Enter again to run it.

Print this page with Cmd+P, or open the compact offline sheet with `make cheatsheet` on the Mac.

## Git selectors

| After Ctrl+G | Picker | Try typing first |
|---|---|---|
| `b` | Branches | `git switch` + space — Select a local branch; Alt+A lists remote branches too. |
| `h` | Commit hashes | `git show` + space — Inspect a commit. |
| `f` | Files | `git diff --` + space — Pick tracked, changed or untracked files. |
| `w` | Worktrees | `cd` + space — Jump to a Git worktree. |
| `s` | Stashes | `git stash show -p` + space — Inspect a stash without applying it. |
| `t` | Tags | `git show` + space — Inspect a tagged revision. |
| `r` | Remotes | `git fetch` + space — Fetch a selected remote. |
| `l` | Reflogs | `git show` + space — Inspect a recent recorded commit. |
| `e` | All refs | `git log` + space — Browse refs; Alt+A adds remote refs. |
| `?` | Help | Show the available shortcuts. |

The letter may also be pressed with Ctrl held (except ?).

## Inside the picker

| Key | Action |
|---|---|
| Type / ↑ / ↓ | Filter / move selection. |
| Tab / Shift+Tab | Mark multiple items where applicable (use a command that accepts them). |
| Ctrl+/ | Cycle the preview layout. |
| Alt+E | Open selected files in your editor (file picker). |
| Ctrl+O | Open in browser where the picker supports it. |
| Esc | Cancel the picker. |
| Alt+A | Branches / hashes / refs: show all, including remote refs where relevant. |
| Alt+Enter | Branches / refs: accept without remote prefix (use for a remote branch to switch locally). |
| Alt+H | Branches: list that branch's commits. |
| Ctrl+D / Alt+F | Hashes: inspect diff / list files. |
| Ctrl+S / Alt+R | Hashes: toggle sort / raw selection; Ctrl+S may be intercepted by terminal flow control. |

**Caution:** Ctrl+X in the stash or worktree picker drops the selected stash or removes the worktree immediately. It is not a selection shortcut. Use plain s after Ctrl+G to avoid terminal flow-control conflicts with Ctrl+S.

## Completion or selector?

Tab uses Zsh completion (options, paths and branches depending on the command); git checkout can legitimately offer files. Prefer git switch followed by Tab for branch-only completion. fzf-git is an explicit selector: Ctrl+G b always opens the Git branch picker.

[Shell guide](../shell/) · [Pinned upstream fzf-git.sh, MIT](https://github.com/junegunn/fzf-git.sh/tree/57ef995e245923ae05721e876c42100a1896ad6c)
