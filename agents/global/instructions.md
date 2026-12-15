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
- Keep project source in visible directories under ~/Developer, on the Mac for native
  work and inside the Linux guest for guest work. Never move host source into the guest
  via a mount, except the one directory of an explicit shared-mode guest
  (docs/shared-workspaces.md).
- Create a linked worktree only when a second writer needs one, and only inside its own
  repository at worktrees/TASK. First add /worktrees/ to that repository's local Git
  exclude file (.git/info/exclude, not tracked). Never create one in .claude, .codex,
  a cache, /tmp or another repository. If a tool's built-in worktree mode cannot use
  this location, run git worktree add worktrees/TASK -b TASK yourself instead.

## Cleanup

- Before creating a worktree, run git worktree list. Before finishing, report every
  worktree, branch, background process, Herdr pane and container the task left behind.
- Remove only what this task created. A worktree is removable when it is idle and
  unlocked, git status --ignored shows nothing you would lose, and its commit is on a
  freshly fetched remote ref. Use git worktree remove without --force; keep anything
  uncertain and say why. Do not delete branches automatically.
- Stop the agent sessions, containers and servers this task started once its work is
  safely retained. Leave caches and images to the scheduled prune and to the user.
- Before saying work is done, run the real tests and show the evidence. Report blockers,
  skipped steps and limits plainly.
- Keep documentation and reports short.
- Keep credentials and personal information out of tracked files.
