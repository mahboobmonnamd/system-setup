---
title: "Isolated Linux (Lima)"
description: "Install the optional guest for approved Linux work and AI coding."
sidebar:
  order: 6
---

**Runs on:** Mac, unless marked Linux. Lima is optional.

:::caution
Confirm VM and Rosetta approval first. Keep Mac secrets, host mounts, engine sockets and signing keys outside the guest. See the [guest contract](../../reference/full/guest-contract/).
:::

## Install and qualify

From the setup checkout on the Mac:

```sh
./scripts/devctl sizing
softwareupdate --install-rosetta --agree-to-license
make vm
devshell
```

Use `make vm MONITOR=1` instead if you want the optional desktop monitor. Existing guests keep their sizes until resized while stopped.

Inside Linux, check `whoami` (expected: `agent`) and the DEVBOX prompt. Exit back to Mac and run:

```sh
devqualify
```

Expected: `Guest acceptance passed`. If qualification fails, stop setup and check `devstatus` and `devctl logs`. Do not use sudo, disable protections or enroll credentials until qualification passes.

Follow the [GitHub enrollment and agent sign-in checklist](../../reference/full/install/#github-and-agent-sign-in) and check the [clipboard isolation requirements](../../reference/full/workflow-qualification/#clipboard-isolation) before autonomous use.

## Daily entry

Use `devshell` from a plain Mac cmux tab to enter the admitted guest. For a reconnect-only path, `devctl reconnect` never starts or provisions the guest. Avoid host Herdr for guest connections.

See [managed workspaces](../../ai-agents/workspaces/) for guest tasks and [maintenance](../../maintenance/updates/) for safe updates.
