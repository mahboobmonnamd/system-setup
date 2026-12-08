---
title: "Neovim (LazyVim)"
sidebar:
  order: 5
---

LazyVim defaults with no custom keymaps. Learn modes with `:Tutor`, then let `Space` and which-key show the rest.

**Launch** `nvim` · `nvim .` · `$EDITOR`

## Built-in help

| Keys / command | Action                                   |
|---------------------|------------------------------------------|
| `:Tutor` | Interactive lesson. Do this first        |
| `Space`, then pause | which-key shows what comes next          |
| `Space` `s` `k` | Search every keymap                      |
| `Space` `?` | Keymaps for the current buffer           |
| `:help topic` | The manual                               |
| `:LazyExtras` | Browse optional language and tool extras |
| `:checkhealth` | Diagnose a broken setup                  |

## Start with these 5

| Keys | Action                                    |
|--------------------|-------------------------------------------|
| `i` / `Esc` | Enter / leave insert mode                 |
| `Ctrl`+`s` or `:w` | Save                                      |
| `Space` `Space` | Find files                                |
| `Space` `/` | Grep the project                          |
| `:q` | Close the window (quit from the last one) |

## Next

| Keys | Action                                                       |
|------------------------------|--------------------------------------------------------------|
| `Space` `e` | File explorer                                                |
| `Space` `g` `g` | lazygit inside Neovim                                        |
| `Shift`+`H` / `Shift`+`L` | Previous / next buffer                                       |
| `Space` `b` `d` | Delete buffer                                                |
| `Space` `w` | Windows menu                                                 |
| `Ctrl`+`h` / `j` / `k` / `l` | Move between Neovim splits (and tmux panes when inside tmux) |
| `g` `d` | Go to definition                                             |
| `g` `r` | References                                                   |
| `K` | Hover docs                                                   |
| `Space` `c` `a` | Code action                                                  |
| `Space` `c` `f` | Format                                                       |
| `Space` `s` `s` | Search symbols                                               |

## Claude Code integration (opt-in)

Off by default. To enable it, run `:LazyExtras` and select `ai.claudecode`, only in the [sandboxed host mode](../../reference/full/development-modes/). Never forward it into the guest.

## Common flows

1.  **Open a file by name**

    `Space` `Space` → type fragments → Enter.

2.  **Find a string, jump, edit**

    `Space` `/` → pick a match → edit → `Esc` → `Ctrl`+`s`.

3.  **Git without leaving the editor**

    `Space` `g` `g` → stage and commit → quit back to Neovim.

4.  **Forgot a key**

    `Space` `s` `k` and type what you want to do.

## Reach for this instead

- :e path/to/file → Space Space
- Guessing a keymap → Space s k
- Mouse to switch splits → Ctrl-h/j/k/l

## Drills

- Work through `:Tutor` once. Repeat the lessons that felt slow.
- Open three files with `Space` `Space` and flip between them. `Shift`+`H`/`L`, no mouse.
- Grep for a known string, change one word, save. `Space` `/`, `Esc`, `Ctrl`+`s`.

Config: `stow/nvim/.config/nvim/` · extras: `lazyvim.json`
