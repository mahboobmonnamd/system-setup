---
title: "lazygit"
sidebar:
  order: 7
---

Full git workflow as a TUI — status, stage, commit, branches, remotes — without juggling flags.

**Launch** `lg` · `lazygit` · in nvim: `Space` `g` `g`

## Built-in help

| Keys / command | Action                        |
|----------------|-------------------------------|
| `?` | Keybindings, in context       |
| `tldr lazygit` | Short examples from the shell |

## Start with these 5

| Keys / command | Action                                                    |
|----------------|-----------------------------------------------------------|
| `?` | Keybindings for the current panel                         |
| `1` … `5` | Jump panels: status / files / branches / commits / stash  |
| `Space` | Stage or unstage (files panel); checkout (branches panel) |
| `c` | Commit                                                    |
| `Shift`+`P` | Push                                                      |

## Next

| Keys / command | Action                                  |
|-----------------------|-----------------------------------------|
| `Tab` / `Shift`+`Tab` | Next / previous panel                   |
| `j` / `k` | Move selection                          |
| `a` | Stage all                               |
| `p` | Pull                                    |
| `Enter` | Enter file / view commit                |
| `d` | Discard change (confirm)                |
| `n` | New branch (from branches panel)        |
| `/` | Filter / search in panel                |
| `x` | Menu of available actions for selection |
| `q` | Quit                                    |

Diffs use `delta` (Latte). Press `?` inside lazygit whenever you forget a key.

## Common flows

1.  **Stage hunk → commit → push**

    Files panel → select file → `Enter` → `Space` on hunks → `Esc` → `c` message → `Shift`+`P`.

2.  **Switch branch**

    `3` (branches) → `/` filter → `Space` to checkout.

3.  **Inspect recent history**

    `4` (commits) → `j`/`k` → `Enter` for diff.

## Reach for this instead

- git status && git add -p → lg → Space on hunks
- git log --oneline --graph → lg → panel 4
- git checkout -b … → lg → 3 → n

## Drills

- Make a tiny edit, open `lg`, stage with `Space`, commit with `c`, quit with `q` — under 30 seconds. Don’t touch the mouse.
- From the commits panel, open a commit and close it without quitting lazygit. `4` → Enter → Esc.
- Open lazygit from nvim via `Space` `gg`, push if needed, quit back to the buffer. Same keys as shell `lg`.

Config: `stow/lazygit/.config/lazygit/config.yml` · alias: `stow/zsh/.config/zsh/aliases.zsh`
