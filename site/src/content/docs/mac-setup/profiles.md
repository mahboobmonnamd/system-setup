---
title: "Personal and work profiles"
description: "Choose the application bundle for your Mac."
sidebar:
  order: 2
---

Personal/work determines machine policy. Choose a developer persona
independently. The default personal setup includes Seyal, Neovim and daily CLI
tools; work defaults to the existing terminal. Choose specialized workloads,
a preferred editor/terminal, and optional AI and virtualization capabilities.

```sh
make profiles
make plan PROFILE=personal
make install PROFILE=personal
```

Use `PROFILES=web DEV_EDITOR=vscode`, `PROFILES=backend CAPABILITIES=go`
or combine personas. `DEV_TERMINAL=existing` and `DEV_EDITOR=existing` keep
your existing choices. `PROFILES=minimal` is a special utility/service-host option.
See [selective development profiles](../../reference/full/development-modes/#selective-development-profiles).
The legacy application bundles below remain available.

| Profile | Command | Includes |
|---|---|---|
| Personal | `make personal` | OrbStack, Loop, Brave, Bitwarden, Obsidian, OpenTofu, backup tools |
| Work | `make work` | Terraform; other apps and containers remain opt-in until approved |

**Separate choices:** installing a container engine and installing a general-purpose agent VM are different decisions. Neither is automatically approved for a work Mac. Do not install both profiles just because both commands appear.

**OrbStack licensing:** personal hardware does not make business use free. Check the [application licensing guidance](../../reference/full/applications/) before using OrbStack for employer or client work.

Inspect your installed packages from the setup checkout:

```sh
make check PROFILE=personal
```

Use `PROFILE=work` for a company laptop. Machine-specific additions belong in the untracked local Brewfile.

See the [complete application inventory and licensing decisions](../../reference/full/applications/) and [dotfiles reference](../../reference/full/dotfiles/).
