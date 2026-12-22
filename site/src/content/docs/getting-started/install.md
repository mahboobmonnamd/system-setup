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
and package plan before installing. The optional Seyal terminal trusts
only the named [Seyal cask](https://github.com/seyal-org/homebrew-tap/blob/main/Casks/seyal.rb);
Gatekeeper remains enabled.

```sh
mkdir -p ~/Developer
git clone https://github.com/mahboobmonnamd/system-setup.git ~/Developer/system-setup
cd ~/Developer/system-setup
make setup
```

## 3. Choose, review and confirm

`make setup` asks in plain words. Move with the arrow keys, press Space to tick or untick and Enter to confirm
(without a capable terminal, type menu numbers or names instead):

1. **Machine:** Personal, Work or Minimal.
2. **Profiles:** Web, Backend, Mobile, Cloud, DevOps, Data, AI video and more; combine as many as you like.
3. **Tools:** your machine and profiles are already ticked (a Personal Mac includes Claude Code and Codex); add or remove any, such as Lima or VS Code.
4. **Git identity and SSH key**, and **macOS settings** (previewed first, confirmed separately; applied automatically only the first time).

It then shows one summary and installs nothing until you confirm. On a Work Mac it asks whether
your employer has approved anything that needs approval. What each choice includes is listed in
[What each setup installs](../../mac-setup/profile-contents/). Mise and curated Zsh are always
included; exclude other parts in automation with `SKIP=macos` or `SKIP=config:NAME`.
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

Open a new terminal and [configure your Git identity](../../mac-setup/git/) when needed.
[Specialized developer profiles](../../mac-setup/profiles/) and
[macOS customization](../../mac-setup/settings/) are optional. See the
[full installation and recovery reference](../../reference/full/install/)
for advanced workflows.
