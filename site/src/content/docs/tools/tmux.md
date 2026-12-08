---
title: "tmux"
sidebar:
  order: 12
---

No target installs tmux or sesh; Herdr is the multiplexer. To use this page: `brew install tmux sesh && make stow PACKAGES=tmux`. The prefix is tmux’s default `Ctrl`+`b`; the splits, pickers and other bindings below come from this repo’s config.

**Launch** `tn work` · `ta work` · `tm`

## Built-in help

| Keys / command | Action                |
|----------------|-----------------------|
| `Ctrl`+`b` `?` | List all key bindings |
| `man tmux` | The manual            |
| `tldr tmux` | Short examples        |

## Start with these 5

| Keys | Action                                          |
|------------------------------|-------------------------------------------------|
| `Ctrl`+`b` `\|` | Split right (keeps directory)                   |
| `Ctrl`+`b` `-` | Split down (keeps directory)                    |
| `Ctrl`+`h` / `j` / `k` / `l` | Move across panes and Neovim splits (no prefix) |
| `Ctrl`+`b` `c` | New window                                      |
| `Ctrl`+`b` `d` | Detach (session keeps running)                  |

## Next

| Keys | Action                                      |
|----------------------------------------------|---------------------------------------------|
| `Ctrl`+`b` `1` … `9` | Switch window                               |
| `Ctrl`+`b` `n` / `p` | Next / previous window                      |
| `Ctrl`+`b` `,` | Rename window                               |
| `Ctrl`+`b` `h` / `j` / `k` / `l` | Focus pane                                  |
| `Ctrl`+`b` `H` / `J` / `K` / `L` | Resize pane by 5 cells                      |
| `Ctrl`+`b` `z` | Zoom / unzoom pane                          |
| `Ctrl`+`b` `x` | Kill pane (no confirm)                      |
| `Ctrl`+`b` `q` then `1` … `9` | Show pane numbers, then type a bare digit   |
| `Ctrl`+`b` `Alt`+`1` / `Alt`+`2` / `Alt`+`5` | Even widths / even heights / tiled          |
| `Ctrl`+`b` `Ctrl`+`arrows` | Resize pane by one cell                     |
| `Ctrl`+`b` `T` | sesh picker: sessions, directories, configs |
| `Ctrl`+`b` `o` | Last sesh session                           |
| `Ctrl`+`b` `s` | Session tree                                |
| `Ctrl`+`b` `N` | Window / pane tree                          |
| `Ctrl`+`b` `(` / `)` | Previous / next session                     |
| `Ctrl`+`b` `$` | Rename session                              |
| `Ctrl`+`b` `Enter` | Copy mode (vi keys): `v` select, `y` copy   |
| `Ctrl`+`b` `r` | Reload tmux.conf                            |
| `Ctrl`+`b` `Ctrl`+`r` | Restore saved sessions (resurrect)          |
| `Ctrl`+`b` `I` | Install TPM plugins                         |
| `Ctrl`+`b` `Ctrl`+`b` | Send a literal Ctrl-b                       |

## Sessions (shell)

| Command | Action                          |
|------------|---------------------------------|
| `tn name` | New named session               |
| `ta name` | Attach                          |
| `tl` | List                            |
| `tk name` | Kill by name                    |
| `tksv` | Kill the tmux server            |
| `tm` | sesh picker from the shell      |
| `tmuxconf` | Edit `~/.config/tmux/tmux.conf` |

Inside the sesh picker: `Ctrl`+`a` all · `Ctrl`+`t` tmux · `Ctrl`+`x` zoxide · `Ctrl`+`d` kill. These are picker keys, not the prefix.

**Claude Code / Codex:** `Shift`+`Enter` for a newline relies on the `extended-keys` settings in this config; after stowing, run `tmux kill-server` and start again. Fallback: `Ctrl`+`J`.

## Common flows

1.  **Start a named project session**

    `tn api` (or `tm`). Detach with `Ctrl`+`b` `d`, return with `ta api`.

2.  **Editor and shell side by side**

    `Ctrl`+`b` `|` → `nvim` in one pane. Move with `Ctrl`+`h`/`l`.

3.  **Leave without killing work**

    `Ctrl`+`b` `d` → close the terminal. Later `ta name`. Continuum auto-saves every 15 minutes.

## Drills

- Create `tn drill`, split right and down, visit every pane. `Ctrl`+hjkl, no prefix.
- Detach, close the terminal, reopen, `ta drill`. Panes are still there.

Config: `stow/tmux/.config/tmux/tmux.conf` · aliases: `stow/zsh/.config/zsh/aliases.zsh`
