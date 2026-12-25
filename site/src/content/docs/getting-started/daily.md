---
title: "Daily workflow"
description: "The few commands you actually use each day, with and without the Linux guest."
sidebar:
  order: 4
---

You only need a handful of commands. Everything else in this site is reference material
for when something goes wrong.

## Mac only (no Linux guest)

1. Open Seyal and go to your project: `cd ~/Developer/my-project`.
2. Start the agent in that folder: `claude` or `codex`.
3. For a second task in parallel, give it its own worktree so two writers never share
   files: `git worktree add worktrees/my-task -b my-task`, then start the agent there.
4. Run `make agent-sandbox` so Claude Code is sandboxed on the Mac. A saved Personal selection allows GitHub CLI reads; Work remains restricted. Codex needs the
   manual merge described under [sandboxed host agents](../../reference/full/development-modes/).

See what the machine is doing with `btop`.

## With the Linux guest

1. On the Mac, run `devshell`. You are now inside Linux as the `agent` user.
2. Clone and work like any other machine: `git clone URL ~/Developer/my-project`, `cd` into it,
   run `claude` or `codex`.
3. Leave an agent running by detaching: Ctrl+B, then Q. Come back with `hl` (list sessions)
   and `ha NAME` (attach).
4. See what is running and how much memory it uses: `top`, `podman stats` and `df -h`.
5. For a second task in parallel, use a worktree:
   `git worktree add worktrees/my-task -b my-task` (add `/worktrees/` to
   `.git/info/exclude` first). See [clones and worktrees](../../ai-agents/workspaces/).

## Cloud and ops tools

Install a CLI only when a project needs it, for example `brew install awscli`, and keep
its credentials out of agent reach: the agent policy already denies `~/.aws`, `~/.kube`,
`~/.azure`, `~/.config/gcloud` and the container sockets. Run cloud and cluster commands
yourself in a normal terminal, not through an agent.
