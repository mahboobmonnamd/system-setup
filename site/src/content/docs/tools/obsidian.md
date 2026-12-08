---
title: "Obsidian"
sidebar:
  order: 11
---

Your notes live in a private vault outside this repo, by default `~/Documents/Notes`. This page is the short shell cheat sheet.

**Try** `obs` · `odaily` · `ocd` · `obsync`

## Built-in help

| Where | Action                                  |
|---------------------|-----------------------------------------|
| `Cmd`+`P` | Obsidian command palette                |
| Settings \> Hotkeys | Every Obsidian shortcut                 |
| `make help` | Repo targets, including the backup ones |

## Start with these 5

| Keys / command | Action                      |
|----------------|-----------------------------|
| `odaily` | Open today’s note           |
| `obs` | Open the vault              |
| `ocd` | Jump into the vault folder  |
| `Cmd`+`P` | Command palette             |
| `Cmd`+`O` | Quick switcher: open a note |

## Next: from the terminal

| Command | What it does                                                |
|------------------------------|-------------------------------------------------------------|
| `obs` | Open the vault in Obsidian                                  |
| `odaily` | Open today’s daily note (creates it if needed)              |
| `ocd` | Jump into the vault folder (handy before starting an agent) |
| `obsync` | Save and push the vault to GitHub now                       |
| `make obsidian-sync` | Same backup, run from this repo                             |
| `make obsidian-sync-install` | Turn on automatic hourly backup                             |

**Personal vault only:** `make obsidian-sync` (like `obsync` and the hourly backup) pushes to a private GitHub repository. Never point it at a work vault. Keep Obsidian’s Restricted mode on (no community plugins).

For a different vault or daily-note folder, set `OBSIDIAN_VAULT` and `OBSIDIAN_DAILY_DIR` in `~/.config/zsh/env.local.zsh`, then run `make obsidian-sync-install` again.

## Everyday flow

1.  **Start the day**

    `odaily` → write in today’s note.

2.  **Back up before you leave**

    Run `obsync`, or let the hourly backup handle it.

## Quick checks

- `ocd` then `pwd` should show your vault.
- `make obsidian-sync` should either say nothing to commit or push cleanly.
