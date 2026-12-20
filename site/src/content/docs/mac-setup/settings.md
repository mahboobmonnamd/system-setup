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

The developer defaults show file extensions and their change warning, Finder
path/status bars, list view, code-safe text input, stable Spaces ordering and
Dock running-app indicators while hiding recent Dock apps. Screenshots default
to the clipboard while preserving the current file-save location. Other
preferences, including appearance, accent behavior, trackpad gestures, Dock pins, cloud
saving, notifications, battery or accessibility preferences.

| Choice | Example for preview; repeat with `make macos` to apply |
|---|---|
| Basic Finder only | `MACOS_SETTINGS=basic make macos-plan` |
| Preserve selected groups | `make macos-plan MACOS_SKIP="dock text"` |
| Fast key repeat | `KEY_REPEAT=fast make macos-plan` |
| Trackpad gestures | `TRACKPAD_GESTURES=1 make macos-plan` |
| Curated Dock | `CURATED_DOCK=1 make macos-plan` |
| Mobile Dock with VS Code | `make macos-plan PROFILES=mobile CAPABILITIES=ios DEV_EDITOR=vscode CURATED_DOCK=1` |
| Screenshot folder / preserve existing destination | `SCREENSHOT_TARGET=file make macos-plan` or `SCREENSHOT_TARGET=preserve make macos-plan` |

The terminal summarizes applied/preserved settings and links to customization.
Verify clipboard behavior in Cmd+Shift+5 → Options.
Skip groups are finder, text, keyboard, dock, trackpad and screenshots.
The optional curated Dock honors the same profile and `SKIP` selection
and only replaces pins when explicitly requested. Clipboard screenshot mode
preserves the file-save location. Affected preference domains are backed up
privately and checked for valid property lists before writes. A backup
failure stops apply. Security settings, sharing, login items and application
permissions remain manual; do not disable OS protections to improve performance.
See the [curated preferences and recovery guide](../../reference/full/install/#curated-macos-preferences)
and [manual macOS checklist](../../reference/full/install/#manual-macos-checklist).
Keys vary with macOS version; verify the real UI. Touch ID for sudo remains a
separate explicit action.
