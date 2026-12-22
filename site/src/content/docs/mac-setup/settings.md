---
title: "macOS settings and dotfiles"
description: "Apply preferences without replacing your personal configuration wholesale."
sidebar:
  order: 3
---

After software selection, review and apply macOS preferences separately, in the
intended non-root user session:

```sh
make macos-plan
make macos
```

The developer policy retains the original curated workstation preferences:
light appearance, fast key repeat, tap-to-click and three-finger drag,
developer-oriented Finder (~/Developer, extensions, list/folders first),
56-point bottom Dock without recents, clipboard screenshots with
~/Screenshots fallback and no window shadow, expanded local save dialogs,
legacy fast resize, CPU-oriented Activity Monitor and battery percentage.
These are our defaults, not Apple's factory defaults. Pinned apps and hot
corners remain opt-in. The basic policy preserves everything except the
minimal Finder preferences and explicit options.

| Choice | Example for preview; repeat with `make macos` to apply |
|---|---|
| Basic Finder only | `MACOS_SETTINGS=basic make macos-plan` |
| Preserve selected groups | `make macos-plan MACOS_SKIP="appearance dock"` |
| Preserve key repeat and accent entry | `KEY_REPEAT=preserve make macos-plan` |
| Preserve trackpad gestures | `TRACKPAD_GESTURES=0 make macos-plan` |
| Override Dock size or position | `make macos-plan DOCK_SIZE=48 DOCK_POSITION=left` |
| Keep existing Dock pins (the curated Dock applies on the first apply only, and not with `PROFILE=work`) | `CURATED_DOCK=0 make macos-plan` |
| Screenshot folder | `SCREENSHOT_FOLDER=preserve make macos-plan` |
| Screenshot shadows | `SCREENSHOT_SHADOW=show make macos-plan` |
| Screenshot destination | `SCREENSHOT_TARGET=file make macos-plan` or `SCREENSHOT_TARGET=preserve make macos-plan` |

The terminal prints every successful applied command, preserved groups, the
backup path and customization guidance. Verify clipboard behavior in
Cmd+Shift+5 → Options. Skip groups: appearance, finder, text, keyboard, dock,
trackpad, screenshots, saving, animations, apps and battery. The optional
curated Dock honors the same profile and `SKIP` selection and only replaces
pins when explicitly requested. The original Library visibility flag and
host-specific battery/Photos settings remain manual. Affected preference domains are backed up
privately and checked for valid property lists before writes. A backup
failure stops apply. Security settings, sharing, login items and application
permissions remain manual; do not disable OS protections to improve performance.
See the [curated preferences and recovery guide](../../reference/full/install/#curated-macos-preferences)
and [manual macOS checklist](../../reference/full/install/#manual-macos-checklist).
Keys vary with macOS version; verify the real UI. Touch ID for sudo remains a
separate explicit action.
