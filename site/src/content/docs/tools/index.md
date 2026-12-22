---
title: "Terminal learning path & cheat sheet"
sidebar:
  order: 1
---

A learning path for the host terminal, shell and tools. Seyal is the macOS terminal; Herdr is installed inside the Lima Linux guest for persistent agent sessions.

Short on time? The [printable cheat sheet](cheatsheet/) has the most-used shortcuts on one page; `make cheatsheet` shows it in the terminal.

## Learning path

1. **[Seyal terminal](https://github.com/seyal-org/seyal)**

   Open Seyal on the Mac and use its in-app help for terminal shortcuts and settings.

2. **[Shell](./shell/)**

   History `Ctrl`+`R` (atuin) · files `Ctrl`+`T` / directories `Alt`+`C` (fzf) · `z name` · `tldr command`.

   Learn the dedicated [fzf-git shortcut sheet](./fzf-git/) and print it for daily practice.

3. **[Herdr in Lima](./herdr/)**

   Enter the guest with `devctl shell` or `devctl reconnect`, then start Herdr there. Press `Ctrl-b ?` for help.

4. **[Neovim](./nvim/)**

   Run `:Tutor`, then use `Space` and which-key to discover keymaps.

5. **[TUIs, as needed](./lazygit/)**

   Use lazygit, k9s and lazydocker when a task calls for them; Yazi is in Lima and optional on macOS.

## Cheat sheet

| Keys / command | Action |
| --- | --- |
| `z name` | Jump to a directory you’ve visited |
| `Ctrl-r` | Search shell history |
| `Ctrl-t` | Fuzzy-pick a file |
| `Alt-c` | Fuzzy-change directory |
| `Ctrl-b ?` | Herdr help, inside the Lima guest |
| `Ctrl-b v` / `Ctrl-b -` | Herdr split right / down |
| `Ctrl-b h/j/k/l` | Herdr focus pane |
| `Ctrl-b c` / `Ctrl-b 1..9` | Herdr new tab / switch tab |
| `Ctrl-b [` | Herdr copy mode |
| `Ctrl-b q` | Herdr detach |
| `Space Space` | Neovim find files |
| `Space s k` | Neovim search keymaps |

## Daily practice

1. Navigate with `cd`, revisit with `z`, and find a file with `Ctrl-t`.
2. Enter Lima from Seyal with `devctl shell`, start Herdr, and practice split, focus, detach and reattach.
3. Use Neovim and lazygit in a disposable repository.
4. Run `make health` on the Mac and use `devctl status` for the guest.

The full install and daily workflow remain in the repository [README](../reference/full/install/).
