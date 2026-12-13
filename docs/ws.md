# ws — Workspace manager

**Run these commands inside the Lima Linux guest.** `ws` (also called `workspace` or `guest-workspace`) manages project checkouts, task leases, build caches and local monitoring. It is not a Mac command, a security boundary between agents, or a replacement for Git.

For the full setup, lifecycle and backup procedures see [Guest workspace guide](guest-workspace.md).

## Quick start

On the Mac:

```sh
devshell
```

Inside Linux, register a project once and start a unique task:

```sh
ws register my-project https://github.com/OWNER/REPO.git
ws start my-project feature-one
ws run feature-one -- claude
```

Replace OWNER and REPO with your repository identity. For Codex, use `ws run feature-one -- codex`. For a shell, use `ws run feature-one -- bash`. `ws run` enters the task checkout before launching the command. Each task has its own checkout and cache. Isolated linked worktrees share Git objects. Shared mode uses independent clones that both Mac and Linux Git can read. Use distinct task names and one leased writer per checkout.

## Projects and task creation

| Command | Purpose |
|---|---|
| `ws help` / `ws help COMMAND` | Show the supported commands and options for the installed revision |
| `ws repos` | List registered project aliases |
| `ws register PROJECT URL` | Register a repository once |
| `ws start PROJECT TASK` | Create a checkout on a unique task branch |
| `ws start PROJECT TASK --ref main` | Choose a starting branch, tag or commit |
| `ws start PROJECT TASK --clone` | Create an independent clone instead of a linked worktree |
| `ws list` | List task states and checkout paths |
| `ws path TASK` | Print a task checkout path for navigation |

The default data root is `~/.local/share/agent-workspace`. The linked task's branch is `workspace/TASK`. Registered worktrees share Git objects, refs and stash; they do not share working files or task-specific caches. See [register and create tasks](guest-workspace.md#2-register-once-and-create-tasks).

## Run agents and recover sessions

| Command | Purpose |
|---|---|
| `ws run TASK -- claude` | Start one leased Claude Code session |
| `ws run TASK -- codex` | Start one leased Codex session |
| `ws run TASK -- bash` | Enter a leased shell to build, test or start an agent |
| `ws sessions` | Inspect task checkouts, named Herdr sessions and reported provider conversation IDs |
| `ws run TASK -- claude --resume ID` | Deliberately resume an existing Claude conversation in its original checkout |
| `ws run TASK -- codex resume ID` | Deliberately resume an existing Codex conversation in its original checkout |

Replace ID with the provider's exact saved conversation ID (omit it for the provider's native picker). Run `ws reopen TASK` first if the task was released. There is no automatic resubmission of an old prompt.

Inside guest Herdr, Ctrl+b then q detaches the client without stopping its panes. To reunite with the existing session, use `hl`, `hr`, or `ha NAME`. A VM restart ends live processes; it does not erase saved conversations or checkouts. See [session recovery](guest-workspace.md#session-recovery) and [Agent workflow](agent-workflow.md).

## Stop, release and reopen

| Command | Purpose |
|---|---|
| `ws stop TASK` | Request shutdown of that task's leased scopes; save work first |
| `ws finish TASK` | Release an idle completed task and mark its cache disposable |
| `ws clean` | Remove eligible released caches older than seven days |
| `ws clean --min-age-days 0` | Remove eligible released caches immediately |
| `ws reopen TASK` | Reactivate the released checkout without changing source or starting an agent |

`finish` and `clean` do **not** delete the checkout, Git history, dirty files or unpublished branches. Do not use them merely to pause a running conversation. Rootless containers or separately started user services can outlive the task scope and must be stopped through their own controller. `ws stop` is not VM maintenance or a blanket process kill. If a security update prevents guest entry while existing workloads block maintenance, use the Mac-side [devctl recover command](maintenance-recovery.md), not `ws clean`.

## Monitor resources

```sh
ws top
ws top --once
ws top --interval 10 --no-storage
ws metrics
ws metrics --task-names
```

The live dashboard is read-only: press Q to exit and R to remeasure storage. Task runs have a 75% guest-memory limit and a process cap; containers outside task scopes are reported separately. Provider usage comes from locally recorded data, not a live quota request. `ws metrics` hides task names by default; `--task-names` is optional. `ws statusline` (or `--quiet`) is intended for the Claude status-line integration, not a general quota command. See [dashboard columns and provider usage](guest-workspace.md#live-resource-monitoring).

## Back up and restore

Prefer the Mac's checked archive commands:

```sh
devctl archive-all /Volumes/ENCRYPTED/workspaces.tar.gz
```

Use a new filename in an existing encrypted destination, close all writers and save the printed SHA-256. For an independent clone, `devctl archive TASK NEW_FILE` is available; linked worktrees require `archive-all`. The lower-level `ws export TASK` and `ws export-all` write gzip tar bytes to stdout and should be used only as part of a reviewed backup procedure.

Inside Linux, the restore syntax is:

```sh
ws --root /home/agent/restored-workspaces restore /home/agent/workspaces.tar.gz --sha256 EXPECTED_SHA256
ws --root /home/agent/restored-workspaces repair-all
```

Use a fresh destination, a trusted recorded checksum, and your own reviewed archive. Compare the restored status, refs, staged/unstaged files, stash and history before relying on it. Never restore over the live workspace root. Refer to the [full backup and restore runbook](guest-workspace.md#5-back-up-and-rehearse-a-restore) for transport and limitations.

## Validation and troubleshooting

- [Disposable VM qualification and recorded results](development-reliability.md)
- [Development modes](development-modes.md)
- [Guest security contract](../vm/SPEC.md)
- [devctl recover — Maintenance blockers](maintenance-recovery.md)
- [VM recovery and maintenance](guest-workspace.md#updates-and-maintenance)
