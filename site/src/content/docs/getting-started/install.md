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
make setup
eval "$(/opt/homebrew/bin/brew shellenv)"
```

## 3. Choose, review and confirm

`make setup` asks for a personal or work Mac, one or more developer profiles,
the foundation parts to keep (Seyal, Mise, curated Zsh, Git/SSH configuration
and macOS preferences) and optional tools grouped by category. It prints the
complete plan and applies nothing until you confirm. Existing configuration
is never replaced: a conflict stops only that package and is listed. macOS
preferences are previewed and applied only with your consent; Git identity,
SSH key and signing setup is offered at the end. Choices are remembered in
`~/.config/system-setup/selection.json`.

```sh
make verify
make setup ADD='aws mobile'
make configure
make update
```

Zsh files are linked only when your login shell is Zsh. `make verify` checks
packages, configuration links and Git identity; [verify functionality](../verify/)
before relying on them.

Open Seyal and [configure your Git identity](../../mac-setup/git/) when needed.
[Specialized developer profiles](../../mac-setup/profiles/) and
[macOS customization](../../mac-setup/settings/) are optional. See the
[full installation and recovery reference](../../reference/full/install/)
for advanced workflows.
