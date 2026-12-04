# Working in this repository

The goal is a reliable, lightweight development workstation, not a platform. Prefer an
established tool or a built-in capability over custom code, and add nothing without a
requirement for it.

## Which model does what

| Role | Claude Code | Codex |
|---|---|---|
| Decisions: architecture, alternatives, hard root causes, critical review | Opus | Astra |
| Implementation, debugging, testing | Sonnet | Sol |
| File reading, discovery, extraction, small bounded tasks | Haiku | Luna |

Use the strongest model for judgment, not for repetitive execution. Whoever reviews a
change must not have written it, and reviews one exact commit. This is a choice made per
task (in Claude Code, `/model opusplan` and a subagent's `model`), not an orchestration
layer to build. A model's usage limit never blocks unrelated work.

## One writer per checkout

One implementation session edits a checkout at a time. Others read only, or work in their
own `git worktree`. Changes you did not make belong to someone else: do not rewrite,
stash or delete them without asking.

## Before calling work done

```sh
python3 -B -m unittest discover -s tests
shellcheck vm/*.sh scripts/*.sh
```

Changes to `scripts/devctl`, `scripts/workspace.py` or `vm/` also need a live run on a
disposable guest (`python3 tests/live_vm.py --disposable`) and record the result in the
pull request. Never use the owner's own guest under `~/.devbox` for tests.
