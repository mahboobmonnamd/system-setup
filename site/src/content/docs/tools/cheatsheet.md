---
title: "Printable cheat sheet"
description: "One page of the most-used shortcuts. Print it from the browser, or run make cheatsheet in a terminal."
sidebar:
  order: 2
---

One page of the shortcuts you use most. Print it from your browser (`Cmd`+`P`), or run `make cheatsheet` in a terminal to read it offline. Each tool's own page has the full list.

## Setup

| Command | Action |
|---|---|
| `make setup` | Choose and install; reapply any time |
| `make setup ADD='aws mobile'` | Add profiles or tools later |
| `make plan` | Preview without changing anything |
| `make verify` | Check packages, configuration and Git identity |
| `make update` | Upgrade the selected packages |
| `make macos-plan` / `make macos` | Preview / apply macOS preferences |
| `mise use node@22` | Pin a runtime version in the current project |

## Shell

| Keys / command | Action |
|---|---|
| `Ctrl`+`R` | Search shell history (atuin) |
| `Ctrl`+`T` | Insert a file path (fzf) |
| `Alt`+`C` | cd into a directory (fzf) |
| `z` `fragment` | cd to a frequently used directory (zoxide) |
| `Tab` | Completion picker (fzf-tab) |
| `→` | Accept the grey suggestion |
| `↑` / `↓` | History matching what you typed |
| `Ctrl`+`X` `Ctrl`+`E` | Edit the current line in `$EDITOR` |
| `ll` / `la` / `lt` | List long / all / tree |
| `mkcd dir` | mkdir -p and cd |
| `reload` | Apply shell config edits |
| `tldr command` | Short examples for a command (utilities tool) |

## Git

| Keys / command | Action |
|---|---|
| `gst` / `gco` / `glog` | Status / checkout / pretty log |
| `gpr` / `gundo` | Create a PR (gh) / soft-undo commits |
| `Ctrl`+`G` then `Ctrl`+`B` | Insert a branch (fzf-git) |
| `Ctrl`+`G` then `Ctrl`+`H` | Insert a commit hash |
| `Ctrl`+`G` then `Ctrl`+`F` | Insert a changed file path |
| `lg` | lazygit |

## lazygit

| Keys | Action |
|---|---|
| `?` | Keybindings for the current panel |
| `1` … `5` | Status / files / branches / commits / stash |
| `Space` | Stage or unstage; check out a branch |
| `a` / `c` | Stage all / commit |
| `p` / `Shift`+`P` | Pull / push |
| `x` / `q` | Actions menu / quit |

## Neovim

| Keys | Action |
|---|---|
| `Space`, then pause | which-key shows what comes next |
| `Space` `Space` / `Space` `/` | Find files / grep the project |
| `Space` `e` | File explorer |
| `Space` `g` `g` | lazygit inside Neovim |
| `Shift`+`H` / `Shift`+`L` | Previous / next buffer |
| `i` / `Esc` | Enter / leave insert mode |
| `Ctrl`+`s` or `:w` / `:q` | Save / close |
| `:Tutor` | Interactive lesson |
