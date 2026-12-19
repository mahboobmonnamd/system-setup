---
title: "Herdr"
sidebar:
  order: 3
---

Herdr provides persistent panes and sessions **inside the Lima Linux guest**. system-setup provisions Herdr and its configuration in Linux. It does not install Herdr on macOS.

## Start Herdr in Lima

From a Mac terminal such as Seyal:

```sh
./scripts/devctl shell
herdr --session work
```

Use `./scripts/devctl reconnect --herdr-browser` to attach to the regular guest session browser without provisioning or starting a stopped VM. Herdr commands affect the guest session only.

## Built-in help

| Command | Use |
| --- | --- |
| `Ctrl-b ?` | Show key bindings |
| `herdr --default-config` | Inspect default settings |
| `herdr --version` | Check the installed guest version |
| `Ctrl-b q` | Detach and leave the session running |

Herdr keeps agent panes alive when the terminal client disconnects. It does not automatically restore an agent after the guest or process stops.

For the host and guest setup, see the [isolated development guide](../../reference/full/isolated-development/).
