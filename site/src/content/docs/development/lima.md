---
title: "Isolated Linux (Lima)"
description: "Install the optional guest for approved Linux work and AI coding."
sidebar:
  order: 6
---

**Runs on:** Mac, unless marked Linux. Lima is optional.

:::caution
Confirm VM and Rosetta approval first. Keep Mac secrets, engine sockets and signing keys outside the guest. Use isolated mode when the agent should have no access to Mac projects. See the [guest contract](../../reference/full/guest-contract/).
:::

## Install and qualify

From the setup checkout on the Mac:

```sh
./scripts/devctl sizing
softwareupdate --install-rosetta --agree-to-license
make vm
devctl up --isolated  # choose --shared instead to mount ~/Developer read/write
devshell
```

Use `make vm MONITOR=1` instead if you want the optional desktop monitor. Existing guests keep their sizes until resized while stopped.

Inside Linux, check `whoami` (expected: `agent`) and the DEVBOX prompt. Exit back to Mac and run:

```sh
devqualify
```

Expected: `Guest acceptance passed`. If qualification fails, stop setup and check `devstatus` and `devctl logs`. Do not use sudo, disable protections or enroll credentials until qualification passes.

Follow the [GitHub enrollment and agent sign-in checklist](../../reference/full/install/#github-and-agent-sign-in) and check the [clipboard isolation requirements](../../reference/full/workflow-qualification/#clipboard-isolation) before autonomous use.

## Optional shared source (experimental)

On creation, `devctl up --shared` mounts the Mac’s entire `~/Developer` read/write as guest `~/Developer`. Keep the trust-sensitive setup checkout at `~/system-setup`. Do not recreate a guest containing unpublished work until a verified backup exists. `devctl shared-path` prints the Mac location, `devctl shared-path TASK` locates a shared checkout, and `devctl pull-file` / `devctl pull-dir` recover existing guest files without Git. See the [shared workspace guide](https://github.com/mahboobmonnamd/system-setup/blob/main/docs/shared-workspaces.md). The isolated default retains its no-host-share boundary.

## Daily entry

Use `devshell` from a plain Mac cmux tab to enter the admitted guest. For a reconnect-only path, `devctl reconnect` never starts or provisions the guest. Avoid host Herdr for guest connections.

See [managed workspaces](../../ai-agents/workspaces/) for guest tasks and [maintenance](../../maintenance/updates/) for safe updates.
