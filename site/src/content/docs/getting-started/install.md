---
title: "Install your Mac"
description: "Install the common workstation tools and the appropriate application profile."
sidebar:
  order: 2
---

**Runs on:** Mac. Use the native ARM64 Terminal.

:::caution[Before installation]
A reset is destructive. First complete the [backup and recovery runbook](../../reference/full/reset/), including a real restore. Use only a reviewed, merged setup revision. On a work Mac, obtain approval for the applications and virtualization you intend to use.
:::

## 1. Prepare macOS

Complete Setup Assistant, install OS updates, enable FileVault, then install Apple's Command Line Tools.

```sh
xcode-select --install
```

Wait for completion. Confirm `xcode-select -p` and `git --version`. On macOS 26+, review the unsigned LockMyKeyboard release and its explicit cask-trust instructions before bootstrap; never disable Gatekeeper globally.

## 2. Install the common tools

The host Brewfile trusts only the named Seyal cask from its third-party tap. Review the [cask source](https://github.com/seyal-org/homebrew-tap/blob/main/Casks/seyal.rb) before bootstrap. This does not disable Gatekeeper.

Use a fresh checkout, or reuse an existing one after inspecting local changes. Confirm the commit is the reviewed revision before running its scripts. Run each step successfully before proceeding; stop if any command fails. For private repositories, authenticate with a scoped credential or register an SSH key first. Never embed a token in a clone URL.

```sh
mkdir -p ~/Developer
git clone https://github.com/mahboobmonnamd/system-setup.git ~/system-setup
cd ~/system-setup
git rev-parse HEAD
make bootstrap
eval "$(/opt/homebrew/bin/brew shellenv)"
make dotfiles
make dev
```

The setup checkout supplies linked Mac shell and application settings. Keep it outside `~/Developer` when that directory is shared with Lima.

## 3. Choose one profile

**Choose exactly one command**, according to your [approved profile](../../mac-setup/profiles/).

| Profile | Command |
|---|---|
| Personal Mac | `make personal` |
| Approved company Mac | `make work` |

After your selected command succeeds:

```sh
make macos
exec zsh -l
```

## 4. Finish and verify

- Follow the [Mac settings and first-launch steps](../../mac-setup/settings/).
- [Verify your setup](../verify/) and [configure Git](../../mac-setup/git/).
- If you need an isolated Linux guest, [install it separately](../../development/lima/).

See the [complete installation checklist](../../reference/full/install/) for prerequisites, all manual checks and optional steps.
