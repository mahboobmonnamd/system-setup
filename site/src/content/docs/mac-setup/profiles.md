---
title: "Personal and work profiles"
description: "Choose the application bundle for your Mac."
sidebar:
  order: 2
---

Choose Personal, Work or Minimal, then any developer profiles (Web, Backend, Mobile, Cloud, DevOps, Data...). Each profile is a preset of tools from one catalogue; see [what each setup installs](../profile-contents/) for the tables.

Profiles preselect tools; they never restrict you. Choose several at once and
add or remove individual tools by category:

```sh
make profiles                                   # profiles, foundation, categories, configurations
make setup                                      # interactive
make setup YES=1 PROFILE=personal PROFILES="web mobile"   # automation
make plan                                       # read-only preview of the remembered selection
make verify
```

Every tool and application the older bundles install is selectable in `make setup`,
grouped by category (languages, mobile, cloud and data, containers, Kubernetes,
developer utilities, AI agents, applications, security). `make install` (packages only) and `make configure` (configuration only) remain
separate; `make configure CONFIGS=starship` configures only that installed tool. `make configure` applies our Zsh, Git, SSH, Neovim, Starship, Atuin
and lazygit configuration to tools you already installed; `CONFIGS=lazygit`
adds one and `SKIP=config:nvim` excludes one. Dependencies (for example Git
configuration for the delta pager) follow automatically.

The general developer persona intentionally installs no language runtime; specialized profiles select mise or Rustup as needed. Package inventory is separate from [functional verification](../../getting-started/verify/).

Review the plan's configuration section and macOS preview before confirming. No per-tool selection is needed.
A profile is a preset of tools from one catalogue; `TOOLS=gcp` adds a tool
to it, `SKIP=aws` removes one, and you can combine profiles. `SKIP=seyal` or
`SKIP=neovim` keep your existing terminal or editor.
Skip exceptions with `SKIP="atuin libpq"` on plan/install/check; this
omits top-level requests, never uninstalls. Foundation parts (`seyal`, `mise`,
`shell`, `git-ssh`, `macos`) can be excluded the same way. Mise manages Node, Go and Python; Rustup
manages Rust. Skipping a manager also omits its runtime provisioning.
AI, containers and virtualization are optional. `PROFILES=minimal` is a
special utility/service-host option.
See [selective development profiles](../../reference/full/development-modes/#selective-development-profiles).
The legacy application bundles below remain available for the maintainer's broader workflow. New users do not need them.

| Profile | Command | Includes |
|---|---|---|
| Personal | `make personal` | OrbStack, Loop, Brave, Bitwarden, Obsidian, OpenTofu, backup tools |
| Work | `make work` | Terraform; other apps and containers remain opt-in until approved |

**Separate choices:** installing a container engine and installing a general-purpose agent VM are different decisions. Neither is automatically approved for a work Mac. Do not install both profiles just because both commands appear.

**OrbStack licensing:** personal hardware does not make business use free. Check the [application licensing guidance](../../reference/full/applications/) before using OrbStack for employer or client work.

Inspect your installed packages from the setup checkout:

```sh
make verify
```

`make verify` reuses your remembered selection (`PROFILE=work` for a company laptop is remembered by `make setup`; employer approval is never remembered). Machine-specific additions belong in the untracked local Brewfile. The older `make check` command compares the legacy bundles.

See the [complete application inventory and licensing decisions](../../reference/full/applications/) and [dotfiles reference](../../reference/full/dotfiles/).
