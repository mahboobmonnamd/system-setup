---
title: "Managed workspaces"
description: "Create and manage a task checkout inside the Linux guest."
sidebar:
  order: 4
---

**Runs on:** Linux. `ws` (also `workspace` or the compatible `guest-workspace`) comes with the guest and is not a requirement for ordinary Mac development.

## Start a task

After [guest setup and enrollment](../../reference/full/install/#github-and-agent-sign-in), inside Linux:

```text
ws register PROJECT REPOSITORY_URL
ws start PROJECT TASK
ws run TASK -- bash
```

Replace uppercase placeholders with your project alias, an authorized repository URL and a unique task name. Review project instructions and toolchain inside the leased shell. You can use ordinary Git commands and start the intended approved development tool there.

## Inspect and finish

| Command | Result |
|---|---|
| `ws repos` | List registered projects |
| `ws list` | List task state and checkout path |
| `ws top` | View resources |
| `ws sessions` | Inspect known sessions and conversations |
| `ws stop TASK` | Stop leased processes; save work first |
| `ws finish TASK` | Release an idle task |
| `ws reopen TASK` | Reopen a released task |
| `ws clean` | Clean eligible released caches, not source |

Use one writer per checkout. Workspaces share the same user, network and credentials and are not separate security boundaries. Task leases do not cover all processes such as rootless containers.

Source is retained after finish/clean, but unpublished work still requires [backup](../../maintenance/backup/). Linked worktrees cannot be archived independently using the legacy task archive.

Read the [full workspace guide](../../reference/full/guest-workspace/) and [ws command reference](../../reference/full/ws/) for options, limits, legacy workflows and restore procedures.
