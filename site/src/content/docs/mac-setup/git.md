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

The script links the managed SSH configuration through GNU Stow, included in the minimal profile, creates or reuses the key, and loads it into Apple Keychain. Use the work profile instead for your approved work account. Enter your name and email; choose a passphrase when creating a key. Register the displayed **public** key as both an Authentication and Signing key in [GitHub SSH settings](https://github.com/settings/ssh/new). Never upload the private key. After registering it, run the printed `ssh -T` verification command.

Before committing in a checkout:

```sh
git whoami
git status -sb
git fetch origin
```

Use the appropriate SSH host alias for work; optional `gh auth login --git-protocol ssh` enables host CLI PR work. Verify identity again when switching repositories.

The Linux guest has its own credentials. Do not copy host SSH keys into it. Use the [guest enrollment procedure](../../reference/full/install/#github-and-agent-sign-in) after qualification.

See the [Git tool guide](../../tools/git/) and [dotfiles reference](../../reference/full/dotfiles/) for multi-account identity configuration.
