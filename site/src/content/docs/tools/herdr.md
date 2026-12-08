---
title: "Herdr"
sidebar:
  order: 4
---

The multiplexer: panes, tabs, workspaces, detach, and agent state. It uses its default keys. Press the prefix `Ctrl`+`b`, release, then the next key. Terminal keys are on the [cmux](../cmux/) page.

**Launch** `hr` · `hn name` · cmux palette “Start Herdr” · in the guest: `herdr`

**Clipboard warning:** the terminal settings tell cmux to deny clipboard reads and ask before writes. Herdr in the guest hands writes to cmux. Herdr *on the Mac* writes the Mac clipboard itself without asking, so never enter the guest, `ssh`, or run an agent from a Herdr pane on the Mac. Whether cmux actually enforces these settings has not been verified.

## Built-in help

| Keys / command | Action                                       |
|--------------------------|----------------------------------------------|
| `Ctrl`+`b` `?` | Every binding, inside Herdr                  |
| `herdr --default-config` | Every setting and default key, with comments |
| `Ctrl`+`b` `s` | Settings                                     |

## Start with these 5

| Keys | Action                              |
|----------------------------------|-------------------------------------|
| `Ctrl`+`b` `?` | Help                                |
| `Ctrl`+`b` `v` | Split right                         |
| `Ctrl`+`b` `-` | Split down                          |
| `Ctrl`+`b` `h` / `j` / `k` / `l` | Focus pane left / down / up / right |
| `Ctrl`+`b` `q` | Detach (panes keep running)         |

## Next

| Keys | Action                                          |
|------------------------|-------------------------------------------------|
| `Ctrl`+`b` `c` | New tab                                         |
| `Ctrl`+`b` `n` / `p` | Next / previous tab                             |
| `Ctrl`+`b` `1` … `9` | Switch to tab                                   |
| `Ctrl`+`b` `Shift`+`T` | Rename tab                                      |
| `Ctrl`+`b` `Shift`+`X` | Close tab                                       |
| `Ctrl`+`b` `x` | Close pane                                      |
| `Ctrl`+`b` `z` | Zoom pane                                       |
| `Ctrl`+`b` `Tab` | Cycle panes                                     |
| `Ctrl`+`b` `r` | Resize mode                                     |
| `Ctrl`+`b` `w` | Workspace picker                                |
| `Ctrl`+`b` `g` | Goto                                            |
| `Ctrl`+`b` `Shift`+`N` | New workspace                                   |
| `Ctrl`+`b` `Shift`+`W` | Rename workspace                                |
| `Ctrl`+`b` `Shift`+`D` | Close workspace (not the Herdr session)         |
| `Ctrl`+`b` `b` | Toggle sidebar                                  |
| `Ctrl`+`b` `o` | Jump to the pane behind a notification          |
| `Ctrl`+`b` `[` | Copy mode                                       |
| `Ctrl`+`b` `e` | Edit scrollback                                 |
| `Ctrl`+`b` `Shift`+`R` | Reload config                                   |
| `Ctrl`+`b` `t` | Scratch terminal popup (the one custom binding) |

## Copy text

Dragging with the mouse only selects; it no longer copies (`copy_on_select = false`). Use copy mode. Holding `Shift` while dragging should let cmux make the selection itself, so `Cmd`+`C` copies without a prompt.

| Keys | Action                                         |
|-----------------------|------------------------------------------------|
| `Ctrl`+`b` `[` | Enter copy mode                                |
| `h` / `j` / `k` / `l` | Move (also `w`/`b`/`e`)                        |
| `/` or `?` | Search forward / back, then `n`/`N`            |
| `v` | Start selection                                |
| `y` | Copy selection                                 |
| `q` or `Esc` | Leave (Esc first clears a selection or search) |

Inside copy mode, `Ctrl`+`b` is still the prefix, not page up; use `PageUp` or `Ctrl`+`u`.

## Sessions (Mac or Linux shell)

| Command | Action                                                              |
|-------------|---------------------------------------------------------------------|
| `hr` | Attach the sole running session, or select with fzf when there are several |
| `hn name` | Create or attach a named session                                    |
| `ha name` | Attach a named session                                              |
| `hl` | List sessions                                                       |
| `hk name` | Stop a session (its panes quit)                                     |
| `hkd name` | Delete session state                                                |
| `hksv` | Stop the Herdr server (all panes)                                   |
| `hrr` | Reload config                                                       |
| `herdrconf` | Edit Herdr config                                                   |

The picker only attaches running sessions. Stop separately with `hk NAME`; this ends the session’s panes. On the Mac these commands act on local Herdr; inside Linux they act on the guest.

## Common flows

1.  **Start the agent day**

    Plain cmux tab → check `devctl status` → use `devctl reconnect` for a running guest when supported, or deliberately start a prepared, stopped guest with `devshell` → `herdr` inside the guest → run agents in panes as described in the [isolated development guide](../../reference/full/isolated-development/) → detach with `Ctrl`+`b` `q`.

2.  **Local terminal work**

    `hr` or “Start Herdr” from the cmux palette, for your own shells only.

3.  **Follow a notification**

    `Ctrl`+`b` `o` inside Herdr; `Cmd`+`Shift`+`U` across cmux tabs. The sidebar also shows blocked agents. cmux notification delivery through the guest’s SSH session is not qualified.

4.  **After editing config**

    `Ctrl`+`b` `Shift`+`R` (or `hrr` on the Mac).

## Reach for this instead

- tmux inside cmux for agents → Herdr in the guest
- Quit the terminal and lose your shells → Ctrl-b q, reopen, reattach
- Ctrl-b Shift+D thinking it stops Herdr → hk name / hksv (Shift+D only closes a workspace)

## Drills

- Open help, split right and down, visit every pane, zoom one and unzoom. `?`, `v`, `-`, `h j k l`, `z`, all after the prefix.
- On the Mac with your own shells: detach, then `hr`. Panes are still there.
- Copy one word of harmless output using copy mode only. `[`, move, `v`, `y`.

**Agent newline:** if `Shift`+`Enter` submits instead of adding a line, use `Ctrl`+`J` (or `\` then Enter). Do not add a `shift+enter=text:\n` remap to the terminal config; it breaks Herdr’s keyboard passthrough.

Config: `stow/herdr/.config/herdr/config.toml` · aliases: `stow/zsh/.config/zsh/aliases.zsh`
