# Guest workspace setup and usage

`workspace` (short form `ws`, compatible name `guest-workspace`) is the task manager inside the isolated Linux VM. It is installed automatically by provisioning; it is not a Mac command or a prerequisite for ordinary Git development.

## Choose a workflow

| Ordinary checkout | Managed workspace |
|---|---|
| Clone under ~/Developer | Linked worktree per task by default for registered repositories |
| Run Claude or Codex directly | Run a leased foreground command |
| Manage build caches yourself | Separate task build caches, released explicitly |
| No task-specific resource cap | 75% of guest RAM and 8192 processes per leased run |

Both workflows share the same Linux user, credentials, network and VM resource allocation. Workspaces are not separate security boundaries. Neither shares the Mac filesystem.

## 1. Start and verify

On the Mac, after completing the README's VM setup and credential enrollment:

```sh
devshell
```

Inside Linux:

```sh
ws --help
ws list
```

An empty list is normal on a new guest. The default storage root is ~/.local/share/agent-workspace; no manual directory creation is needed.

## 2. Register once and create tasks

Inside Linux:

```text
ws register <project> <repository-url>
ws start <project> <task>
ws run <task> -- <command>
```

Replace the angle-bracket placeholders; do not type the brackets. `<project>` is a short alias you choose, `<repository-url>` is the GitHub HTTPS clone URL (format: `https://github.com/OWNER/REPO.git`), `<task>` is a unique task name, and `<command>` is the program to run.

Example:

```sh
ws register nerik https://github.com/seyal-org/nerik.git
ws start nerik feature-one
ws run feature-one -- claude
```

Use `ws repos` to see registered projects and `ws list` to see tasks. For example, `ws start nerik review-one --ref main` selects a particular starting branch.

Registration downloads Git objects once into the hidden `.repositories` directory under the workspace root. Each registered task fetches updates, creates a linked checkout and a unique `workspace/TASK` branch. Use `--ref` to select a branch, tag or commit; for independent review select the exact reviewed commit. Without it the registered origin's default branch is used. Worktrees share refs, Git config, objects and stash, but not working files or task caches. Use `ws start nerik isolated-task --clone` for an independent clone. Existing URL/path-based `guest-workspace start URL TASK` invocations remain independent clones for compatibility. Existing tasks require no migration. Do not remove the registered repository while worktrees depend on it.

## 3. Run and develop

Inside Linux:

```sh
ws run feature-one -- bash
git status -sb
```

Review the project's toolchain and instructions, then start `claude` or `codex` normally. Run project tests, inspect the diff, commit and push your task branch as appropriate. Exit the agent, then exit the leased shell. To resume, run `ws run feature-one -- claude --continue` (or enter Bash and resume there). To keep a running agent alive while leaving its view, detach from Herdr rather than exiting Claude; stopping the VM stops the process.

A task permits only one leased run at a time. Separate tasks can run concurrently, including in separate guest Herdr panes. To inspect a task from another shell, use the path printed by `ws list`; that shell is outside its lease and limits. Avoid concurrent writers in a checkout.

Alternatively, from a Mac terminal, after the task exists:

```sh
devctl run feature-one -- claude
```

This refreshes GitHub credentials from Mac Keychain and attaches the terminal to the leased process.

## 4. Inspect, stop and finish

| Command (Linux) | Purpose |
|---|---|
| `ws list` | Show tasks, states and checkout paths |
| `ws stop feature-one` | Stop the task's leased processes; save work first |
| `ws reopen feature-one` | Reactivate a released checkout without changing source |
| `ws finish feature-one` | Release an idle task and declare its build cache disposable |
| `ws clean` | Remove eligible released caches after seven days |
| `ws clean --min-age-days 0` | Remove eligible released caches immediately |

Finish and clean preserve source checkouts. Do not use finish to pause a conversation. Detach Herdr to keep the process alive; exit an agent to stop execution, then use its native resume command in the same checkout. If already released, use ws reopen first.

### Session recovery

From a Linux shell, use `ws list` for checkouts and `hl` (herdr session list) for terminal sessions. These are different inventories. Attach a named Herdr session with `ha NAME`. For a stopped Claude conversation, reopen the workspace if needed and run `ws run TASK -- claude --resume`. For Codex use `ws run TASK -- codex resume`. Select the saved conversation, not a workspace ID. A VM restart stops running processes; conversation recovery is not process checkpointing. Do not launch a second writer in an active checkout. Preserve original checkout paths and agent history when recovering work.

### Updates

For a host-only change use the relevant Mac installation or reload command; do not run devup. Guest provisioning and ordinary stop refuse when agent-owned workloads are detected, including detached Herdr and remote-control processes. Save work and explicitly stop those workloads first. The check is conservative and point-in-time, so do not start remote tasks during maintenance. Never force-stop merely to apply an update.

 Review, push and back up unpublished work before deleting any checkout yourself. Rootless containers and separate systemd user scopes are outside the task limits and must be stopped separately. All tasks share the fixed VM capacity.

### Live resource monitoring

Inside Linux, for example in a second Herdr pane:

```sh
ws top              # live; q quits, r remeasures disk
ws top --once       # one report, also used when output is not a terminal
ws top --interval 10 --no-storage
```

`ws top` is read-only. It takes no lease and creates nothing; use the commands above to stop or finish tasks.

| Column | Meaning |
|---|---|
| LEASE | `held`: a `ws run` holds the task. `orphan`: processes remain in a task scope without the lease |
| PROCS, CPU | Processes in the task's scopes; CPU over the last interval, where 100% is one CPU |
| MEM, LIMIT | cgroup `memory.current` and `memory.max`. MEM includes file cache, which counts against the limit |
| WSET | MEM minus inactive file cache: closer to what the task cannot give back |
| RUN | Age of the oldest running scope |
| CHECKOUT, CACHE | Allocated disk measured with `du` at low priority, every five minutes. Shared Git objects are listed under the registered project. `≥` marks a lower bound: part of the tree could not be read, such as files owned by a rootless container |

Containers and your other processes are listed separately under OUTSIDE TASK LEASES: task limits do not cover them, so a task row is not a project's total consumption. A `-` means not measured, never zero.

### Provider usage

`ws top` shows what Claude Code and Codex recorded on this machine. Nothing is requested from a provider and no credential file is opened.

| | Five-hour and weekly remaining | Tokens today |
|---|---|---|
| Codex | From its session files, as of the last turn | From its session files |
| Claude Code | Only through its status line, set up below; Pro and Max plans, after a session's first reply | From its session transcripts |

To record Claude limits, add this to `~/.claude/settings.json` inside Linux:

```json
{ "statusLine": { "type": "command", "command": "ws statusline" } }
```

If you already have a status line script, pass it the same input too: `input=$(cat); printf '%s' "$input" | ws statusline --quiet` followed by your own command reading `$input`. Only the percentages and reset times are saved, under `~/.local/state/devmon`.

Each value shows when it was observed. It is marked STALE after 30 minutes, and unknown once its window has reset since then; it is never assumed to be full again. Refreshing the screen does not make provider data newer. Token counts are this machine's observations, from midnight local time, not a quota or a bill. They depend on the tools' local file formats, which can change with an upgrade.

`ws metrics` prints the VM, workspace counts and provider usage as JSON, without task, project, process or container names.

For anything else the native tools remain available: `systemd-cgtop`, or `systemctl --user show 'agent-task:*.scope'`.

## 5. Archive before reset — important limitation

For an independent clone, stop the task and close its leased shell. On the Mac:

```sh
devctl archive feature-one /Volumes/ENCRYPTED/feature-one.tar.gz
```

Replace the destination with an existing encrypted backup location and unused filename. Record the printed SHA-256 and verify a restore inside a guest before erasing anything. Managed-task archives exclude disposable caches, credentials and ordinary ~/Developer checkouts; back those checkouts and application data up separately.

**Linked worktrees:** the current single-task archive deliberately refuses linked checkouts because their Git metadata and objects are outside the task directory. Before resetting, stop every task and preserve the entire shared Git repository and all associated linked checkouts together, including unpublished, untracked and ignored data. Verify a restore with Git worktree repair and fsck. Until a verified shared-repository backup is available, use independent clones for tasks requiring single-task archives; do not erase the Mac or delete shared repository data. See [reset and recovery](reset.md#guest-work).

See [operating guide](operating-guide.md#control-and-cleanup) for resource and lifecycle details, and [reset and recovery](reset.md#guest-work) for backup requirements.
