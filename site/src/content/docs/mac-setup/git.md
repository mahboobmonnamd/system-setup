---
title: "Git and SSH"
description: "Set the correct identity and signing configuration for each repository."
sidebar:
  order: 4
---

**Runs on:** Mac, in the setup checkout.

```sh
./scripts/git_setup.sh personal
```

`make setup` offers this at the end. The script links the managed Git configuration and the curated SSH config (an existing `~/.ssh/config` is kept, not replaced) through GNU Stow (included even in the minimal profile; delta, Neovim and other tools are not needed), creates or reuses the key, and loads it into Apple Keychain. Use the work profile instead for your approved work account. Enter your name and email; choose a passphrase when creating a key. Register the displayed **public** key as both an Authentication and Signing key in [GitHub SSH settings](https://github.com/settings/ssh/new). Never upload the private key. After registering it, run the printed `ssh -T` verification command.

It then proves the identity loads in a scratch repository (`./scripts/git_setup.sh --check`, also part of `make verify`). If you already have `~/.gitconfig`, setup stops without replacing it: move it to `~/.gitconfig.local`, which the managed config includes last.

Before committing in a checkout:

```sh
git whoami
git status -sb
git fetch origin
```

Use the appropriate SSH host alias for work; optional `gh auth login --git-protocol ssh` enables host CLI PR work. Verify identity again when switching repositories.

The Linux guest has its own credentials. Do not copy host SSH keys into it. Use the [guest enrollment procedure](../../reference/full/install/#github-and-agent-sign-in) after qualification.

See the [Git tool guide](../../tools/git/) and [dotfiles reference](../../reference/full/dotfiles/) for multi-account identity configuration.
