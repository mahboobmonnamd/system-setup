---
title: "macOS settings and dotfiles"
description: "Apply preferences without replacing your personal configuration wholesale."
sidebar:
  order: 3
---

**Runs on:** Mac, in the setup checkout.

```sh
make host-config
make dotfiles
make macos
```

The default macOS settings preserve pinned Dock apps. Optional choices include:

| Command | Effect |
|---|---|
| `CURATED_DOCK=1 make macos` | Pin Apps (or Launchpad), Safari, cmux, Brave, Obsidian and Bitwarden where installed; backs up existing Dock settings |
| `HOT_CORNERS=1 make macos` | Shift + bottom-right corner shows Desktop |
| `SCREENSHOT_TARGET=file make macos` | Save screenshots to the Screenshots directory |
| `make touchid` | Optional Touch ID for sudo |

## Manual checks

- Turn on the firewall and FileVault; review sharing, security updates, login items and application permissions.
- Choose Light appearance and check terminal readability.
- Configure the supported battery charging limit and screenshot destination.
- Launch cmux and Neovim once; set up approved container and personal apps as applicable.
- For Loop, grant Accessibility manually and choose non-conflicting shortcuts.

Complete the [full manual macOS and first-launch checklist](../../reference/full/install/#manual-macos-checklist) and consult the [dotfiles and configuration reference](../../reference/full/dotfiles/).

Reload Zsh after shell changes. Review your existing personal settings before replacing them.
