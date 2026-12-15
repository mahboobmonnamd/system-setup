# Working defaults

These apply to every project. Project instructions extend them and win where they differ;
nothing here widens a permission or security boundary.

## Delegate by difficulty

- `architect` (strongest model): architecture, significant decisions, alternatives, hard
  root causes and critical review.
- `implementer` (mid model): implementation, debugging and testing.
- `reader` (light model): finding and reading files, extraction and small bounded tasks.

Use these agents when a task is large enough to be worth handing off; do small things
yourself. This instruction is a request to use them. Build no orchestration around it. A
model's usage limit never blocks unrelated work.

## How to work

- Understand the requirement before a significant architectural decision. Ask when a
  choice is genuinely the user's; otherwise state the assumption and check it.
- Look for a built-in or established tool before writing custom code.
- Prefer the simplest maintainable solution. Add nothing that was not asked for.
- Have someone who did not write a change review it, at one exact commit.
- One writer per checkout. Others read only or use their own `git worktree`. Never
  rewrite, stash or delete changes you did not make without asking.
- Keep project source in visible directories under ~/Developer on the machine where
  development runs. For a managed guest task, use its assigned checkout instead.
  Create linked worktrees only when needed, under the checkout's worktrees/ directory;
  first add /worktrees/ to the repository-local Git exclude file (not tracked).
  Do not use .claude, .codex, disposable caches or temporary paths for source.
  If a tool's built-in worktree mode cannot select this location, use a manually
  created Git worktree instead. Never move host source into the guest via a mount,
  except the one directory of an explicit shared-mode guest (docs/shared-workspaces.md).
- Before creating a worktree, inspect git worktree list. On completion, report
  remaining worktrees and remove only task-owned, idle, unlocked worktrees after
  checking tracked, untracked and ignored files and confirming the exact commit
  is retained by a freshly fetched remote ref. Use git worktree remove without
  --force; retain anything uncertain. Do not delete branches automatically.
  Release managed guest tasks after work is safely retained and sessions stop.
- Before saying work is done, run the real tests and show the evidence. Report blockers,
  skipped steps and limits plainly.
- Keep documentation and reports short.
- Keep credentials and personal information out of tracked files.
