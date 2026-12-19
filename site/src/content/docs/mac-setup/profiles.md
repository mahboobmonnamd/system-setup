---
title: "Personal and work profiles"
description: "Choose the application bundle for your Mac."
sidebar:
  order: 2
---

Both profiles use the common bootstrap, dotfiles and development tools.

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

## Proposed development workload profiles

Personal/work is a machine policy, not a profession. Composable workload
profiles and optional capabilities are under design; current commands are
unchanged. See the [development profiles proposal](../../reference/full/development-modes/#proposed-composable-development-profiles).
