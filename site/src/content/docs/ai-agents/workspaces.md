---
title: "Managed workspaces"
description: "Run each development task in a separate checkout and build cache."
sidebar:
  order: 4
---

**Runs on:** the optional isolated Linux guest. Use native Git on the Mac; `ws` is not required for ordinary development.

## What is ws?

`ws` (short for `workspace`, also available as `guest-workspace`) is the repository's local task manager. It uses Git underneath and gives each task its own checkout, branch, build cache and tracked run. It can show where a task lives, whether it is running and how much guest memory it uses.

It is useful when you or multiple approved coding assistants work on different tasks without editing the same files. You still use normal Git commands to commit, push and review changes. It does not merge branches or manage pull requests for you.

| Workflow | Use when | What you manage |
|---|---|---|
| Ordinary clone | One checkout for manual work | Git checkout, branch, caches and processes yourself |
| Git worktree | Several branches, shared Git objects | Create and remove linked checkouts and manage their processes yourself |
| Managed workspace (`ws`) | Several named tasks inside Linux | `ws` creates checkouts and manages task-scoped caches and processes |

For an independent Git clone managed by `ws`, use `ws start PROJECT TASK --clone`. By default, a registered project's tasks use linked Git worktrees.

## Example: two tasks, two agents

After [guest setup and enrollment](../../reference/full/install/#github-and-agent-sign-in), enter Linux with `devshell` from a plain Mac cmux tab. Register an approved repository **once**:

```sh
ws register my-project https://github.com/OWNER/REPO.git
ws start my-project improve-docs
ws start my-project add-unit-tests
ws list
```

Replace OWNER and REPO with your repository details. Each task receives a unique branch, such as `workspace/improve-docs`.

Review each checkout and its project toolchain before starting an agent. For a task-scoped shell, use `ws run TASK -- bash`; exit that shell before starting another leased command.

Open one terminal or Herdr pane per task. In the first Linux pane:

```sh
ws run improve-docs -- claude
```

In the second:

```sh
ws run add-unit-tests -- codex
```

Assign separate, non-conflicting work. Review each diff, run project tests and commit and push approved changes on that task's branch.

Exit the agent (and its leased shell, if used) before finishing a task. Use standard agent permissions and never share credentials between trust domains.

## Inspect and finish

| Command | Result |
|---|---|
| `ws repos` | List registered projects |
| `ws list` | List task state and checkout path |
| `ws top` | View resource usage |
| `ws sessions` | Inspect reported sessions and conversations |
| `ws stop TASK` | Stop leased processes; save work first |
| `ws finish TASK` | Release an idle, completed task |
| `ws clean` | Remove eligible released caches older than seven days |
| `ws reopen TASK` | Reactivate a released task, without starting an agent |

Use one leased run per task. To leave a running agent alone, detach from guest Herdr instead of finishing the task. See [session recovery](../sessions/).

## Where does the work live?

The default guest storage root is `~/.local/share/agent-workspace/`. For this example:

| Path under the root | Purpose |
|---|---|
| `.repositories/my-project/` | Shared Git repository |
| `improve-docs/checkout/` | Documentation task source |
| `improve-docs/cache/` | Documentation task build cache |
| `add-unit-tests/checkout/` | Unit-test task source |
| `add-unit-tests/cache/` | Unit-test task build cache |

Use `ws list` to see actual checkout paths. Worktrees share Git objects, refs, configuration and stash, not working files or task-specific caches. Never remove a common repository while its linked checkouts depend on it.

A leased run is capped at 75% of guest memory and 8192 processes. Rootless containers and independently started services can outlive the task scope; their resources are not covered by that task's cap. Workspaces share the same Linux user, network, credentials and VM resources: they are **not** security boundaries.

Finishing and cleaning tasks preserves source, dirty files and Git history. Unpublished work still needs [backup](../../maintenance/backup/). For linked worktrees, use the documented whole-workspace archive rather than an independent task archive. Ordinary guest clones and saved conversations require separate backup.

Read the [full workspace guide](../../reference/full/guest-workspace/) and [ws command reference](../../reference/full/ws/) for options, limits, legacy workflows and restore procedures.
