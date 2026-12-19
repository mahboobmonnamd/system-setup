---
title: "Personal and work profiles"
description: "Choose the application bundle for your Mac."
sidebar:
  order: 2
---

Personal/work determines machine policy. Use selective profiles when you do not
need the whole development environment. The legacy application bundles below
remain available.

```sh
make profiles
make plan PROFILE=personal PROFILES=minimal
make install PROFILE=personal PROFILES=minimal
```

Add `CAPABILITIES=containers` only when you need a new container engine.
See [selective development profiles](../../reference/full/development-modes/#selective-development-profiles)
for mobile, web, backend, full stack, systems, cloud, DevOps and data examples,
work approvals, runtime choices and manual setup.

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
