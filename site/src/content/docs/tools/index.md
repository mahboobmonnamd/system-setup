---
title: "Terminal learning path & cheat sheet"
sidebar:
  order: 1
---

A learning path that leans on each tool’s built-in help and standard keys. Take one step at a time; keep the cheat sheet below for lookups.

## Learning path

Loop (personal Mac): grant Accessibility manually, open Settings and choose a radial-menu trigger such as right Control. Practice halves, thirds and maximize, then export your verified keybinds. [Loop documentation](https://github.com/MrKai77/Loop). Do not reuse cmux or Herdr shortcuts.

1.  **[Terminal: cmux](./cmux/)**

    Tabs `Cmd`+`T` · splits `Cmd`+`D` / `Cmd`+`Shift`+`D` · command palette `Cmd`+`Shift`+`P` · notifications `Cmd`+`I`\
    *Move on when this is automatic:* opening, splitting and finding the tab that wants you, without the mouse.

2.  **[Shell](./shell/)**

    History `Ctrl`+`R` (atuin) · files `Ctrl`+`T` / directories `Alt`+`C` (fzf) · `z name` · `tldr command`\
    *Move on when this is automatic:* you reach for history and `z` before retyping a command or path.

3.  **[Herdr basics](./herdr/)**

    Prefix `Ctrl`+`b` · help `?` · split `v` / `-` · focus `h`/`j`/`k`/`l` · detach `q` (each after the prefix). Then workspaces `w` and copy mode `[`.\
    *Move on when this is automatic:* you split, move, detach and reattach without opening help.

4.  **[Neovim](./nvim/)**

    `:Tutor` first · then `Space` and pause for which-key · `Space` `s` `k` searches keymaps · `:help`\
    *Move on when this is automatic:* you edit, save and quit without thinking about modes.

5.  **[TUIs, as needed](./lazygit/)**

    Start with lazygit (`lg`, `?` for keys). Add [yazi](./yazi/) (`y`), [k9s](./k9s/) and [lazydocker](./lazydocker/) (`lzd`) only when a task calls for them.\
    *Move on when this is automatic:* a daily stage, commit and push happens in lazygit by reflex.

6.  **[References](./git/)**

    Look up, do not memorize: [Git identities](./git/) (`git whoami`) and [Obsidian](./obsidian/) (`odaily`).\
    *Move on when this is automatic:* you check identity before a first commit in a new clone.

## Cheat sheet

| Keys / command | Action                                             |
|---------------------------------------|----------------------------------------------------|
| `Cmd`+`Shift`+`P` | cmux: command palette                              |
| `Cmd`+`T` | cmux: new tab                                      |
| `Cmd`+`D` / `Cmd`+`Shift`+`D` | cmux: split right / down                           |
| `Option`+`Cmd`+`arrows` | cmux: focus pane                                   |
| `Cmd`+`B` / `Option`+`Cmd`+`B` | cmux: left / right sidebar                         |
| `Cmd`+`I` / `Cmd`+`Shift`+`U` | cmux: notifications / latest unread                |
| `z` `name` | Jump to a directory you’ve visited (zoxide)        |
| `Ctrl`+`R` | Fuzzy-search shell history (atuin)                 |
| `Ctrl`+`T` | Fuzzy-pick a file into the command line (fzf)      |
| `Alt`+`C` | Fuzzy-cd into a directory (fzf)                    |
| `tldr` `command` | Short examples for a command                       |
| `ll` / `lt` | Rich listing / tree (eza)                          |
| `Ctrl`+`b` `?` | Herdr: help (Ctrl-b is the prefix)                 |
| `Ctrl`+`b` `v` / `Ctrl`+`b` `-` | Herdr: split right / down                          |
| `Ctrl`+`b` `h` / `j` / `k` / `l` | Herdr: focus pane                                  |
| `Ctrl`+`b` `c` / `Ctrl`+`b` `1` … `9` | Herdr: new tab / switch tab                        |
| `Ctrl`+`b` `z` / `Ctrl`+`b` `x` | Herdr: zoom / close pane                           |
| `Ctrl`+`b` `w` / `Ctrl`+`b` `g` | Herdr: workspace picker / goto                     |
| `Ctrl`+`b` `[` | Herdr: copy mode                                   |
| `Ctrl`+`b` `o` | Herdr: jump to notification                        |
| `Ctrl`+`b` `t` | Herdr: scratch terminal popup (the one custom key) |
| `Ctrl`+`b` `q` | Herdr: detach                                      |
| `hr` / `hn` `name` / `hl` | Herdr on the Mac: attach / create-or-attach / list |
| `Space` `Space` | Neovim: find files                                 |
| `Space` `s` `k` | Neovim: search keymaps                             |
| `Ctrl`+`s` | Neovim: save (or `:w`)                             |
| `lg` / `y` / `k9s` / `lzd` | lazygit / yazi / k9s / lazydocker                  |
| `obs` / `odaily` / `ocd` | Open vault / today’s note / jump to vault folder   |

## Seven daily practice sessions

1.  **Day 1 — Navigation:** visit three directories with cd, then revisit with z and find a file with Ctrl-T.
2.  **Day 2 — Shell:** retrieve a previous command with Ctrl-R, edit it with Ctrl-A/Ctrl-E and look up a new command with tldr.
3.  **Day 3 — cmux:** create Development, AI agents and Infrastructure workspaces; split and switch panes using the palette and standard shortcuts.
4.  **Day 4 — Herdr (optional):** for local terminal work, use Herdr only for your own Mac shells. For agents, use a plain cmux tab to enter the qualified guest first. Use Ctrl-b ? to discover split, focus, resize and detach. Reattach without restarting the session.
5.  **Day 5 — Neovim:** run :Tutor, edit a disposable file, search, save and quit; use which-key to discover actions.
6.  **Day 6 — Lazygit:** in a disposable repository inspect a diff, stage, commit and review the log.
7.  **Day 7 — Integrated workflow:** run tests and inspect changes in your chosen project environment. If working in a managed guest task, exit the leased shell, finish the task and clean released caches. Run make health on the Mac.

Keep cmux for Mac workspaces and Herdr for guest agents. Do not launch guest SSH from host Herdr. Repeat each exercise until you can do it without the guide.

## How to practice

1.  **Ask the tool first**

    Each tool page opens with its built-in help. Try that before looking here.

2.  **Five keys, then more**

    Drill “Start with these 5” without the mouse; read “Next” only when they stick.

3.  **Print if it helps**

    Pages are print-friendly. Keep a sheet by the keyboard for the first few days.

## Opt-in

[tmux](./tmux/) is not installed. Herdr is the multiplexer; read the tmux page only if you add it yourself.

Install and bootstrap stay in the repo [README](../reference/full/install/). This guide only covers what you type every day.
