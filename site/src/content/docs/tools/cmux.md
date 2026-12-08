---
title: "cmux"
sidebar:
  order: 2
---

The terminal: tabs, splits, a command palette and agent notifications. It uses its default shortcuts.

**Open** cmux app · `Cmd`+`Shift`+`P` for everything else

## Built-in help

| Where | Action                                      |
|--------------------------------|---------------------------------------------|
| `Cmd`+`Shift`+`P` | Command palette: search actions by name     |
| Settings \> Keyboard Shortcuts | The full, current shortcut list             |
| Hold `Cmd` | Shortcut hint chips appear on the interface |
| `cmux help <topic>` | Help for the command-line tool              |

## Start with these 5

| Keys | Action                                   |
|-------------------------|------------------------------------------|
| `Cmd`+`Shift`+`P` | Command palette                          |
| `Cmd`+`T` | New tab                                  |
| `Cmd`+`D` | Split right                              |
| `Cmd`+`Shift`+`D` | Split down                               |
| `Option`+`Cmd`+`arrows` | Focus pane (cmux panes, not Herdr panes) |

## Next

| Keys | Action                                            |
|------------------------|---------------------------------------------------|
| `Cmd`+`I` | Notifications                                     |
| `Cmd`+`Shift`+`U` | Jump to the latest unread                         |
| `Cmd`+`B` | Toggle the sidebar                                |
| `Option`+`Cmd`+`B` | Toggle the right sidebar                          |
| `Cmd`+`↑` / `Cmd`+`↓` | Previous / next prompt (shell integration)        |
| `Cmd`+`Shift`+`,` | Reload configuration                              |
| Palette: “Start Herdr” | Opens Herdr on the Mac in a new tab (no shortcut) |
| `cmuxconf` | Edit `cmux.json`                                  |
| `Option` = Alt | Needed for the `Alt`+`C` fzf directory jump       |

cmux reads `~/.config/ghostty/config` for theme, font and terminal behaviour, including clipboard rules and the `surface-tab-bar-font-size` / `sidebar-font-size` chrome sizes.

“Start Herdr” is for your own local terminal work. For the guest or an agent, use a plain cmux tab; see the [clipboard warning](../herdr/).

## Common flows

1.  **Scroll to the last command’s output**

    `Cmd`+`↑` jumps prompt to prompt, faster than hunting scrollback.

2.  **Answer whoever is waiting**

    `Cmd`+`Shift`+`U` for the latest unread, or `Cmd`+`I` for the list.

3.  **Start an agent session**

    Plain cmux tab → check `devctl status` → use `devctl reconnect` for a running guest when supported, or deliberately start a prepared, stopped guest with `devshell` → `herdr` inside the guest.

4.  **After editing config**

    `Cmd`+`Shift`+`,` reloads it.

## Reach for this instead

- Hunting through menus → Cmd+Shift+P
- Scroll forever to find output → Cmd+↑ prompt jump
- Checking every tab for a waiting agent → Cmd+Shift+U

## Drills

- Open a tab, split it right and down, then visit every pane. `Option`+`Cmd`+arrows, no mouse.
- Run three commands, then `Cmd`+`↑` back to the first. Feel the prompt boundaries.
- Confirm `Alt`+`C` opens fzf directories. If it types ç instead, Option is not acting as Alt.

Config: `stow/cmux/.config/cmux/cmux.json` · `stow/ghostty/.config/ghostty/config`
