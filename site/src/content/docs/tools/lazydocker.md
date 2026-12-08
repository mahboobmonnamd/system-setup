---
title: "lazydocker"
sidebar:
  order: 10
---

Containers, images, volumes, and logs in one TUI. Docker CLI talks to OrbStack on personal (Colima on work).

**Launch** `lzd` · `lazydocker` · first: `open -a OrbStack`

## Built-in help

| Keys / command | Action                        |
|-------------------|-------------------------------|
| `?` | Keys for the current panel    |
| `tldr lazydocker` | Short examples from the shell |

## Start with these 5

| Keys / command | Action                               |
|----------------|--------------------------------------|
| `?` | Help                                 |
| `j` / `k` | Move selection                       |
| `[` / `]` | Previous / next tab in the main view |
| `m` | View container logs                  |
| `q` | Quit                                 |

## Next

| Keys / command | Action                              |
|----------------|-------------------------------------|
| `1` … `6` | Focus panels                        |
| `Enter` | Focus the main panel                |
| `Esc` | Return                              |
| `/` | Filter the list                     |
| `s` | Stop container                      |
| `r` | Restart container                   |
| `a` | Attach to container                 |
| `Shift`+`E` | Exec a shell in the container       |
| `d` | Remove container or image (confirm) |
| `e` | Hide / show stopped containers      |
| `x` | Menu of actions                     |

If the UI is empty: open OrbStack (or `colima start` on work), then `docker ps` to confirm the daemon, then `lzd` again.

## Common flows

1.  **Tail logs for a misbehaving container**

    `lzd` → select container → `m` → watch → `q` when done.

2.  **Shell into a container**

    Select → `Shift`+`E` → work → exit shell → still in lazydocker.

3.  **Prune junk images**

    Images panel → select dangling/unused → `d` carefully.

## Reach for this instead

- docker ps && docker logs -f → lzd → select → m
- docker exec -it … sh → lzd → Shift+E
- docker system df / prune guesswork → lzd images/volumes panels

## Drills

- Open OrbStack, run any container (`docker run -d nginx`), open `lzd`, find it, open logs, stop it. All from the TUI.
- Without looking at `?`, visit each panel by number and land back on containers. Muscle for panel awareness.

Alias: `lzd` in `stow/zsh/.config/zsh/aliases.zsh` · runtime: OrbStack (personal) / Colima (work) + docker CLI (see README)
