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

`make setup` is interactive and uses plain words and menu numbers, not internal
names. It asks, in order: the machine setup (Personal, Work or Minimal), your
developer profiles (Web, Backend, Mobile and so on), optional individual tools
(choose several), then whether to set up your Git identity and SSH key and
whether to apply the previewed macOS preferences (a separate confirmation). It
ends with one summary and asks before installing anything. What each choice
installs is listed in [What each setup installs](../../mac-setup/profile-contents/).
Personal includes Seyal, Brave, Bitwarden and the developer foundation; Work
omits them and every AI agent; Minimal is only Git, Stow, jq and ripgrep.
Lima, UTM, Claude Code and Codex are optional tools. Foundation parts and
configuration can be changed under "advanced"; exclude parts in automation with
`SKIP='mise macos'`. Homebrew and GNU Stow are installed automatically.
Choices are remembered in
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
