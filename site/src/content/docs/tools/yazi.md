---
title: "yazi"
sidebar:
  order: 8
---

Terminal file manager. The `y` wrapper cds your shell into the directory you browsed when you quit.

Installed in Lima; optional on macOS: `brew install yazi`, then reload Zsh.

**Launch** `y` (preferred) · `yazi` (no cd-on-quit)

## Built-in help

| Keys | Action          |
|-------------|-----------------|
| `~` or `F1` | Help: every key |

## Start with these 5

| Keys / command | Action                                         |
|-----------------------|------------------------------------------------|
| `h` / `j` / `k` / `l` | Parent / down / up / enter                     |
| `Space` | Toggle selection                               |
| `.` | Toggle hidden files                            |
| `/` | Find in the current list                       |
| `q` | Quit; the shell cds here when launched via `y` |

## Next

| Keys / command | Action                                     |
|-------------------|--------------------------------------------|
| `Enter` | Open                                       |
| `v` | Visual mode                                |
| `y` / `x` / `p` | Copy / cut / paste                         |
| `d` / `Shift`+`D` | Trash / delete permanently                 |
| `r` | Rename                                     |
| `a` | Create file (end with `/` for a directory) |
| `f` | Filter the list                            |
| `s` | Search file names                          |
| `z` | Jump with fzf                              |
| `Shift`+`Z` | Jump with zoxide                           |
| `g` `h` | Go home                                    |

## Common flows

1.  **Browse then work in that folder**

    `y` → navigate with hjkl → `q` → prompt is now in that directory.

2.  **Peek then open in nvim**

    Navigate onto a file → `Enter` (opens with configured opener) or quit and `nvim` the path.

3.  **Bulk move**

    `Space` select files → `x` cut → navigate to dest → `p` paste.

## Reach for this instead

- cd; ls; cd; ls… → y → q
- open Finder for one rename → y → r
- mv a/b c/d with long paths → y → x → p

## Drills

- From home, `y` into `system-setup`, quit with `q`, confirm `pwd`. Must use the `y` function, not raw `yazi`.
- Toggle hidden files with `.`, find a dotfile, toggle back. Same key both ways.

Wrapper: `y()` in `stow/zsh/.config/zsh/functions.zsh`
