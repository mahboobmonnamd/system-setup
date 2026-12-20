---
title: "Personal and work profiles"
description: "Choose the application bundle for your Mac."
sidebar:
  order: 2
---

Personal/work determines machine policy. Choose a developer persona
independently. Each developer persona is a ready-made recommendation, not
a list of tools for users to choose. The foundation includes Seyal on personal
Macs (existing terminal on work Macs), Neovim and the curated Zsh toolset.

| Persona | Recommended stack in addition to the foundation |
|---|---|
| developer | Terminal, editor, Git and Zsh foundation |
| web | Node, project-managed frontend/testing tools |
| backend | Python, uv, HTTP and PostgreSQL clients |
| fullstack | Node and Python, HTTP and PostgreSQL clients |
| mobile | Android Studio, Flutter, manual Xcode setup |
| systems | Rust, C/C++, cmake, profiling |
| cloud | IaC, AWS CLI, YAML |
| devops | Kubernetes, Helm, shell and YAML tools |
| data | Python, uv, DuckDB |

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
Advanced overrides are optional: `PROFILES=backend CAPABILITIES=go` replaces
Python; `PROFILES=mobile CAPABILITIES=ios` replaces the broad mobile stack;
`PROFILES=cloud CAPABILITIES=gcp` replaces AWS. You can combine personas.
`DEV_TERMINAL=existing` and `DEV_EDITOR=existing` keep your existing choices.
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
