---
title: "Working with clones and worktrees"
description: "Use plain Git checkouts for agent tasks in the guest and on the Mac."
sidebar:
  order: 4
---

**Runs on:** the optional isolated Linux guest, and the Mac. No special tool is needed: use plain Git.

## One project

In the guest (`devshell`):

```sh
git clone https://github.com/OWNER/REPO.git ~/Developer/my-project
cd ~/Developer/my-project
claude   # or: codex
```

Review project instructions, changes and tests before accepting results. Commit and push approved work with normal Git commands.

## Parallel tasks

Give each task its own worktree so two writers never share files. Exclude the folder from Git once per repository:

```sh
echo /worktrees/ >> .git/info/exclude
git worktree add worktrees/improve-docs -b improve-docs
git worktree add worktrees/add-unit-tests -b add-unit-tests
```

Open one terminal or Herdr pane per task, `cd` into its worktree and start an agent there. Assign separate, non-conflicting work.

| Herdr command | Result |
|---|---|
| `hl` | List sessions |
| `ha NAME` | Attach to a session |
| `hn NAME` | Create a session |
| `hk NAME` | Kill a session |

Detach from a running agent with Ctrl+B, then Q. See [session recovery](../sessions/).

## Limits

Worktrees share Git objects, refs, configuration and stash, not working files. Never remove the main clone while its worktrees depend on it. All checkouts share the same Linux user, network, credentials and VM resources, so they are **not** security boundaries.

Check resource use with `top`, `podman stats` and `df -h` in the guest, or `btop` on the Mac.

## Backup

Push branches to Git. For a single file or an idle directory, use `devctl pull-file ABSOLUTE_GUEST_PATH NEW_MAC_FILE` or `devctl pull-dir ABSOLUTE_GUEST_PATH NEW_MAC_TGZ` from the Mac. See [backup](../../maintenance/backup/).
