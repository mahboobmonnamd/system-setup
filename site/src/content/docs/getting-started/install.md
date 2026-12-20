---
title: "Install your Mac"
description: "Install the curated developer workstation on Apple Silicon."
sidebar:
  order: 2
---

Use native Apple Silicon Terminal. No reset is required. Back up existing
data and settings first; before erasing a Mac, verify a real restore with
the [recovery runbook](../../reference/full/reset/). On a work Mac, obtain
approval and use the [work profile](../../mac-setup/profiles/).

## 1. Prepare

Install Apple's Command Line Tools and wait for them to finish.

```sh
xcode-select --install
```

## 2. Install

Run each command in order; stop on errors. Inspect the reviewed revision
and package plan before installing. The personal developer profile trusts
only the named [Seyal cask](https://github.com/seyal-org/homebrew-tap/blob/main/Casks/seyal.rb);
Gatekeeper remains enabled.

```sh
mkdir -p ~/Developer
git clone https://github.com/mahboobmonnamd/system-setup.git ~/Developer/system-setup
cd ~/Developer/system-setup
make plan PROFILE=personal
make install PROFILE=personal
eval "$(/opt/homebrew/bin/brew shellenv)"
```

## 3. Configure and finish

On a fresh account, apply the curated settings. Keep existing personal
configuration and resolve Stow conflicts before linking; preview macOS
preferences before applying them.

```sh
make stow
bash scripts/install_fzf_git.sh
make macos-plan
make macos
make check-profile PROFILE=personal
```

Zsh files are linked only when your login shell is Zsh. The developer
preferences default screenshots to the clipboard; the terminal lists every
successful settings command, backup location and customization choices. `check-profile` checks installed packages;
[verify functionality](../verify/) before relying on them.

Open Seyal and [configure your Git identity](../../mac-setup/git/) when needed.
[Specialized developer profiles](../../mac-setup/profiles/) and
[macOS customization](../../mac-setup/settings/) are optional. See the
[full installation and recovery reference](../../reference/full/install/)
for advanced workflows.
