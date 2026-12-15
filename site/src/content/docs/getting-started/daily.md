---
title: "Daily workflow"
description: "The few commands you actually use each day, with and without the Linux guest."
sidebar:
  order: 4
---

You only need a handful of commands. Everything else in this site is reference material
for when something goes wrong.

## Mac only (no Linux guest)

1. Open cmux and go to your project: `cd ~/Developer/my-project`.
2. Start the agent in that folder: `claude` or `codex`.
3. For a second task in parallel, give it its own worktree so two writers never share
   files: `git worktree add worktrees/my-task -b my-task`, then start the agent there.
4. Run `make agent-sandbox` once so Claude Code is sandboxed on the Mac. Codex needs the
   manual merge described under [sandboxed host agents](../../reference/full/development-modes/).

See what the machine is doing with `btop`.

## With the Linux guest

1. On the Mac, run `devshell`. You are now inside Linux as the `agent` user.
2. Clone and work like any other machine: `git clone URL ~/Developer/my-project`, `cd` into it,
   run `claude` or `codex`.
3. Leave an agent running by detaching: Ctrl+B, then Q. Come back with `hl` (list sessions)
   and `ha NAME` (attach).
4. See what is running and how much memory it uses: `ws top`.

## Do I need `ws`?

Usually not. `ws` is optional. It adds three things on top of plain Git:

- a separate checkout and build cache for each task (`ws start`),
- a lease so only one agent writes to a checkout and the guest is not updated under a
  running agent (`ws run`),
- a memory and process limit for each run.

Use it when several agents run at once or you want those limits. For one task at a time,
the plain clone above is simpler and fully supported. Commands are in the
[ws reference](../../reference/full/ws/).

## Cloud and ops tools

Install a CLI only when a project needs it, for example `make add NAME=awscli`, and keep
its credentials out of agent reach: the agent policy already denies `~/.aws`, `~/.kube`,
`~/.azure`, `~/.config/gcloud` and the container sockets. Run cloud and cluster commands
yourself in a normal terminal, not through an agent.
