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
- Before saying work is done, run the real tests and show the evidence. Report blockers,
  skipped steps and limits plainly.
- Keep documentation and reports short.
- Keep credentials and personal information out of tracked files.
