---
title: "Verify installation"
description: "Confirm that the selected workstation profile works before relying on it."
sidebar:
  order: 3
---

## Mac

Open Seyal or a new Terminal window. From the setup checkout:

```sh
brew --version
git --version
nvim --version
make verify
```

`make verify` uses your remembered selection (or the same `PROFILE`/`PROFILES` selectors) and checks packages, configuration links and that your Git identity resolves. It is read-only; it is not a functional or security qualification.
Use the [functional verification guide](../../reference/full/install/#functional-verification)
to exercise the selected shell, editor, terminal and language runtimes. The
general developer profile intentionally installs no language runtime.

- Verify your terminal and MAC environment label.
- Verify `git whoami` and access to a repository you are permitted to use.
- Open the tools you intend to use. Run a small project-specific build or test.

## Optional Linux guest

After [installing the guest](../../development/lima/), run the Mac-side qualification before enrollment or autonomous use:

```sh
devqualify
```

A running VM is not proof of isolation. Repeat qualification after a controlled stop/start, check the clipboard protections and verify the intended agent and project workflow. See the [workflow checks](../../reference/full/workflow-qualification/) and [disposable guest qualification](../../reference/full/development-reliability/).

## After a reset

Verify restored personal files, vaults, unpublished source and required data. Complete a new encrypted backup before retiring the old one.
