---
title: "Git and worktrees"
description: "Keep parallel tasks in separate checkouts."
sidebar:
  order: 4
---

A Git worktree gives you a separate working directory and branch without making a second complete copy of the repository.

From the intended repository, inspect its state before editing:

```sh
git status -sb
git worktree list
```

Use one writer per checkout. Keep additional linked worktrees visible under a locally ignored `worktrees/` directory. Do not use hidden agent-owned directories for new manual worktrees.

Before deleting a worktree, inspect tracked, untracked and ignored files; confirm unpublished work has been backed up and verify the exact commit is retained by the remote. Use Git's own worktree removal without forcing it; retain anything uncertain.

For agent tasks inside Linux, [managed workspaces](../../ai-agents/workspaces/) create a separate task worktree by default. They share Git objects but do not form separate security boundaries. Always back up the common repository and linked checkouts together.

See the [operating guide](../../reference/full/operating-guide/) for storage and cleanup details.
