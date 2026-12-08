---
title: "Shell"
sidebar:
  order: 3
---

Jump, search history, pick files — without typing full paths or scrolling `history`.

**Where** `zsh` (cmux / any terminal)

## Built-in help

| Keys / command | Action                                              |
|----------------|-----------------------------------------------------|
| `tldr command` | Short, practical examples (installed by `make dev`) |
| `man command` | The full manual                                     |
| you-should-use | Reminds you of an alias when you type the long form |
| `Ctrl`+`R` | atuin: search what you ran before                   |

## Start with these 5

| Keys / command | Action                                 |
|------------------|----------------------------------------|
| `Ctrl`+`R` | Fuzzy-search all shell history (atuin) |
| `Ctrl`+`T` | Insert a file path (fzf + bat preview) |
| `Alt`+`C` | cd into a directory (fzf + eza tree)   |
| `z` `fragment` | cd to a frecent directory (zoxide)     |
| `tldr` `command` | Short examples for a command           |

## Next

| Keys / command | Action                                                          |
|---------------------------------|-----------------------------------------------------------------|
| `Ctrl`+`/` | Toggle fzf preview pane                                         |
| `Tab` | fzf-tab completion picker                                       |
| `→` | Accept autosuggestion (grey text)                               |
| `Esc` `Esc` | Prepend `sudo` to current/previous command                      |
| `Ctrl`+`A` / `Ctrl`+`E` | Start / end of line                                             |
| `ll` / `la` / `lt` | eza long / all / tree                                           |
| `..` / `...` / `....` | Up one / two / three directories                                |
| `hn` / `ha` / `hl` / `hk` | Herdr named session: create-or-attach / attach / list / stop    |
| `hr` / `hrr` / `hksv` | Herdr attach (fzf if many) / reload config / stop server        |
| `json` / `yaml` | Pretty-print with jq / yq                                       |
| `mkcd dir` | mkdir -p + cd                                                   |
| `kill_port 3000` | Kill process on a port                                          |
| `reload` | `exec zsh` — apply config edits                                 |
| `Ctrl`+`X` `Ctrl`+`E` | Edit current line in `$EDITOR`                                  |
| `↑` / `↓` | Prefix-aware history (only cycles matching prefix)              |
| `Ctrl`+`P` / `Ctrl`+`N` | Same prefix-aware history backward / forward                    |
| `Ctrl`+`G` then `Ctrl`+`B` | Insert git branch (fzf-git)                                     |
| `Ctrl`+`G` then `Ctrl`+`H` | Insert commit hash                                              |
| `Ctrl`+`G` then `Ctrl`+`F` | Insert changed file path                                        |
| `Ctrl`+`G` then `Ctrl`+`S` | Insert stash                                                    |
| `gst` / `gco` / `glog` | status / checkout / pretty log                                  |
| `gco-fzf` / `gbd-fzf` | Checkout / delete branches via fzf                              |
| `gpr` / `gundo` | Create PR (gh) / soft-undo commit(s)                            |
| `lg` / `lzd` / `y` / `k` | lazygit / lazydocker / yazi / kubecolor                         |
| `kcc` / `kgctx` / `kuc` / `kns` | kubectl current-context / list / use-context / set ns           |
| `kgp` / `kgpa` / `kl` / `klf` | get pods / all-ns / logs / follow                               |
| `tn` / `ta` / `tm` | tmux aliases; only after installing the [opt-in tmux](../tmux/) |

## Common flows

1.  **Land in a project fast**

    `z` + a unique fragment of the folder name → you’re there. No `cd ~/Developer/…`.

2.  **Replay a past command**

    `Ctrl`+`R` → type a few words → Enter. Prefer this over arrowing through history.

3.  **Build a command with paths**

    Type the command, `Ctrl`+`T` to insert a file, or `Alt`+`C` to jump first.

4.  **Checkout without remembering the branch**

    `gco-fzf` → fuzzy pick → Enter.

## Reach for this instead

- cd ~/Developer/foo/bar → z bar
- history \| grep … → Ctrl-R
- ls -la → ll
- find . -name → fd / Ctrl-T
- git checkout \<branch\> → gco-fzf

## Drills

- Jump to this repo with `z system-setup` (or a shorter fragment). No tab-completing a long path.
- Find any past `brew` or `make` command with `Ctrl`+`R` and re-run it. Type 2–3 distinctive chars, not the whole line.
- From anywhere, insert a nested file path into `bat ` using only `Ctrl`+`T`. Preview should show bat on the right.

Config: `stow/zsh/.config/zsh/{aliases,exports,functions,fzf,plugins}.zsh` · local: `env.local.zsh`
