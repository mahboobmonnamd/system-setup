---
title: "k9s"
sidebar:
  order: 9
---

The lazygit of Kubernetes — vim keys, logs, exec, port-forward. Shell alias `k` is kubecolor-wrapped kubectl for one-off commands.

**Launch** `k9s` · context: `kubectx` · namespace: `kubens`

## Built-in help

| Keys / command | Action                        |
|----------------|-------------------------------|
| `?` | Keys for the current view     |
| `tldr k9s` | Short examples from the shell |

## Start with these 5

| Keys / command | Action                                                  |
|----------------|---------------------------------------------------------|
| `?` | Help for the current view                               |
| `:` `pods` | Jump to a resource view (also `:deploy`, `:svc`, `:ns`) |
| `/` | Filter                                                  |
| `l` | Logs                                                    |
| `Esc` | Back / clear                                            |

## Next

| Keys / command | Action               |
|-------------------|----------------------|
| `:` `ns` | Namespaces           |
| `j` / `k` | Move selection       |
| `Enter` | Describe / drill in  |
| `s` | Shell into container |
| `Shift`+`F` | Port-forward         |
| `d` | Describe             |
| `y` | YAML                 |
| `e` | Edit resource        |
| `Ctrl`+`d` | Delete (confirm)     |
| `Ctrl`+`c` / `:q` | Quit                 |

Outside k9s: `kgp` / `kcc` (current context) / `kgctx` / `kuc` / `kns`, or `stern <prefix>` for multi-pod logs. `kubectx`/`kubens` also work for switching.

## Common flows

1.  **Find a crashing pod**

    `k9s` → `:``pods` → `/` filter by name → select → `l` logs → `d` if you need events.

2.  **Exec and poke around**

    Select pod → `s` → shell → exit → still in k9s.

3.  **Port-forward a service locally**

    Select pod/svc → `Shift`+`F` → set ports → test in browser → stop forward when done.

## Reach for this instead

- kubectl get pods -A \| grep → k9s → / filter
- kubectl logs -f … → k9s → l
- kubectl exec -it … -- sh → k9s → s

## Drills

- Against a kind cluster: open k9s, switch to pods with `:``pods`, filter, open logs, go back. No kubectl for this drill.
- From the shell, use `k get ns` once, then do the same discovery only inside k9s. Feel when TUI beats one-liners.

Alias `k` → kubecolor in `stow/zsh/.config/zsh/aliases.zsh` · cluster tools from the Kubernetes and container tools (kind, stern, helm, kustomize)
