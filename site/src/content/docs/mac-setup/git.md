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

`make setup` offers this step. Normal setup verifies and reuses a complete identity without prompts or changes. If repair is needed, it retains existing keys and reuses the profile's saved name/email; only missing details are requested. A key is generated only if neither key file exists. Use the work profile for your approved work account. To deliberately change an identity, run `bash scripts/git_setup.sh --edit personal` (or `work`). Conflicting Git or SSH configurations are preserved and reported as errors, not silently replaced.

Optional GitHub registration is explicit: `bash scripts/git_setup.sh --register personal` (or `work`). If GitHub CLI is signed in, the script checks existing authentication and signing keys on the named account before offering to upload missing or unverified keys. Upload, clipboard copy and browser opening each require consent (default no). Alternatively, review [GitHub SSH settings](https://github.com/settings/keys) manually. Never upload a private key. Verify live access separately with `ssh -T git@github.com` (or `ssh -T git@github.com-work`).

Local setup proves the identity loads in a scratch repository (`./scripts/git_setup.sh --check`, also part of `make verify`). If you already have `~/.gitconfig`, setup stops without replacing it: move it to `~/.gitconfig.local`, which the managed config includes last.

Before committing in a checkout:

```sh
git whoami
git status -sb
git fetch origin
```

Use the appropriate SSH host alias for work; optional `gh auth login --git-protocol ssh` enables host CLI PR work. Verify identity again when switching repositories.

The Linux guest has its own credentials. Do not copy host SSH keys into it. Use the [guest enrollment procedure](../../reference/full/install/#github-and-agent-sign-in) after qualification.

See the [Git tool guide](../../tools/git/) and [dotfiles reference](../../reference/full/dotfiles/) for multi-account identity configuration.

