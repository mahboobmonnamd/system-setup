# Guest workspace setup and usage

`workspace` (short form `ws`, compatible name `guest-workspace`) is the task manager inside the isolated Linux VM. It is installed automatically by provisioning; it is not a Mac command or a prerequisite for ordinary Git development. See the [dedicated ws command reference](ws.md) for the condensed commands.

## Choose a workflow

| Ordinary checkout | Managed workspace |
|---|---|
| Clone under ~/Developer | Linked worktree per task by default for registered repositories |
| Run Claude or Codex directly | Run a leased foreground command |
| Manage build caches yourself | Separate task build caches, released explicitly |
| No task-specific resource cap | 75% of guest RAM and 8192 processes per leased run |

Both workflows share the same Linux user, credentials, network and VM resource allocation. Workspaces are not separate security boundaries. Neither shares the Mac filesystem, except the single `~/Developer/Developer-vm` directory in explicit [shared mode](shared-workspaces.md).

## 1. Start and verify

On the Mac, after completing the README's VM setup and credential enrollment:

```sh
devshell
```

Inside Linux:

```sh
ws help
ws help run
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
ws register my-project https://github.com/OWNER/REPO.git
ws start my-project feature-one
ws run feature-one -- claude
```

Use `ws repos` to see registered projects and `ws list` to see tasks. For example, `ws start my-project review-one --ref main` selects a particular starting branch.

Registration downloads Git objects once into the hidden `.repositories` directory under the workspace root. Each registered task fetches updates, creates a linked checkout and a unique `workspace/TASK` branch. Use `--ref` to select a branch, tag or commit; for independent review select the exact reviewed commit. Without it the registered origin's default branch is used. Worktrees share refs, Git config, objects and stash, but not working files or task caches. Use `ws start my-project isolated-task --clone` for an independent clone. Existing URL/path-based `guest-workspace start URL TASK` invocations remain independent clones for compatibility. Existing tasks require no migration. Do not remove the registered repository while worktrees depend on it.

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

This refreshes the seven-day GitHub memory caches from Mac Keychain and attaches the terminal to the leased process. For an already-running agent, use `devctl credentials refresh` from a separate Mac terminal; no agent restart is required.

### Optional AI tools

See [AI toolkit](ai-toolkit.md). Pinned Serena is installed during explicit guest maintenance; the memory MCP is installed only on request. Check `ai-toolkit status`, then activate and run analysis inside the intended leased checkout. Keep indexes per checkout, not in the shared Git object store or a global memory database.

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

Use `ws sessions` for registered projects, task checkouts, named Herdr servers, reported agent pane IDs and saved conversations that explicitly record a managed checkout path. `hr` picks a Herdr session, `hl` lists servers and `ha NAME` attaches. Running describes the server, not whether a client is attached. Missing or unrecognized provider metadata is not evidence that a conversation has stopped; use the provider's native picker from the original checkout.

- **Keeping processes alive:** start the leased command in guest Herdr, then detach Herdr. After closing cmux, reconnecting, or restarting the **Mac app**, use the same named guest Herdr server. Host reboot or VM restart cannot be relied on to preserve processes.
- **Recovering saved work:** after a VM restart, attach Herdr to restore the layout. Check that the effective guest Herdr configuration has `[session] resume_agents_on_restore = false` before restarting the server. Provisioning only seeds a missing user config; it does not overwrite existing preferences. Run `ws reopen TASK` if released, then `ws run TASK -- claude --resume [ID]` or `ws run TASK -- codex resume [ID]` (omit the ID for the native picker). Do not type the bracketed placeholders. No helper automatically resumes execution or submits a prompt.
- **Failed creation:** an incomplete task name remains reserved. Inspect it for files and branch/worktree metadata; use a new name to keep working. Do not remove the incomplete directory or prune records before backing up anything worth keeping.

### Updates and maintenance

| Change | Action |
|---|---|
| Mac app or menu-bar app | Update only that app, then relaunch it. No guest command. |
| Mac shell/configuration | `make host-config stow`; open a new Mac shell or reload the relevant app configuration. |
| Documentation | Pull the change. No host or guest update is needed. |
| Compatible guest workspace, monitor or shell assets | Reconnect with `devshell` or `devctl reconnect`. Check `devctl status`; when idle, run `devctl up` for a file-only refresh. Existing shells may need a fresh shell. |
| Guest pinned Claude/Codex/Herdr, credential helper or security/infrastructure | Run `devctl up` during idle maintenance; these are full provisioning changes. An old stamp with unclassifiable changes also requires maintenance. |
| Lima creation template | Back up and plan a separate migration. Provisioning does not re-create or silently change an existing instance's template. |

Ordinary stop, both archive commands and disruptive updates refuse busy guests. Close active host clients and gracefully exit agents, Herdr servers and background workloads first. Host and guest locks block managed starts; the process probe catches unmanaged work already running. A start that bypasses managed admission (for example a directly scheduled user service) can still race the probe. Do not initiate such work during maintenance. A refusal does not terminate anything. Treat `devctl stop --force` as an emergency action, not an update step. If provisioning is interrupted, inspect `devctl logs`, resolve the error and retry `devctl up` when idle. Never create a ready stamp manually.

If security or infrastructure changes prevent reconnection but detached processes block maintenance, use the Mac recovery command. It is named for recovering the ability to perform safe maintenance, not for restoring files or resuming agents. See the [devctl recover reference](maintenance-recovery.md) for the output, security checks and a step-by-step explanation:

```sh
devctl recover
```

This lists the same blocking workloads used by the maintenance check (PID, elapsed seconds, process name and exact recovery target), without entering a shell, starting the VM, refreshing credentials or changing readiness stamps. Prefer saving and gracefully exiting through existing guest terminals. If those are unavailable, inspect the list and, **only if you accept possible loss of unsaved work**, request SIGTERM for one existing process:

```sh
devctl recover --terminate TARGET --confirm
```

Replace TARGET with the exact token printed for that process. Recovery refuses stale targets, idle services and processes that cannot be signaled as the unprivileged agent account. An `(inspect only)` row (for example a container process using a subordinate UID) cannot be terminated by this command; stop it through its existing controller/session if possible. SIGTERM is a request, not a guarantee of exit or saving work; a service may ignore it or respawn. To request shutdown of **all eligible current blockers** at once, after saving work and accepting the risk to unsaved sessions:

```sh
devctl recover --all --confirm
```

This snapshots the blockers once, requests SIGTERM for eligible descendants before their parents, waits briefly and checks again. Newly started, respawned, inspect-only or unresponsive processes are reported rather than repeatedly signaled or force-killed. Cleanup exits nonzero if blockers remain; it never provisions or removes files. Close remaining host clients and run `devctl up` only when idle (or use `devctl recover --all --confirm && devctl up` to apply updates only after cleanup succeeds). Normal admission and provisioning checks remain in force.

### Live resource monitoring

Inside Linux, for example in a second Herdr pane:

```sh
ws top              # live; q quits, r remeasures disk
ws top --once       # one report, also used when output is not a terminal
ws top --interval 10 --no-storage
```

Meters turn yellow when use reaches 80% or a limit has 20% left, and red at 95% or 5% left; set `NO_COLOR` for plain text. Containers are named by `podman ps`, which `ws top` runs only while containers are running; Podman may maintain its own runtime files when asked.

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

Provisioning adds the status line that records Claude limits to the guest's `~/.claude/settings.json`, if it has none. It does this once: delete the entry and it stays deleted. The entry is:

```json
{ "statusLine": { "type": "command", "command": "ws statusline" } }
```

If you already have a status line script, pass it the same input too: `input=$(cat); printf '%s' "$input" | ws statusline --quiet` followed by your own command reading `$input`. Only the percentages, reset times and when they were seen are saved, under `~/.local/state/devmon`; a session seen for the first time is dated by the last reply in its transcript.

Each value shows when it was observed. It is marked STALE after 30 minutes, and unknown once its window has reset since then; it is never assumed to be full again. Refreshing the screen does not make provider data newer. Token counts are this machine's observations, from midnight local time, not a quota or a bill. They depend on the tools' local file formats, which can change with an upgrade.

`ws metrics` prints the VM, workspace counts and provider usage as JSON, without task, project, process or container names. `--task-names` adds active tasks for the Mac menu option of the same purpose.

For anything else the native tools remain available: `systemd-cgtop`, or `systemctl --user show 'agent-task:*.scope'`.

## 5. Back up and rehearse a restore

Save work, exit agents and detached Herdr servers, stop other guest writers, and close guest terminals. On the Mac:

```sh
devctl archive-all /Volumes/ENCRYPTED/workspaces.tar.gz
```

Use an existing encrypted destination and an unused filename. Save the printed SHA-256 separately. The private archive contains all managed checkouts, shared objects once, refs, reflogs, stash, stage, dirty and ignored files. Disposable caches and leases are excluded. External worktrees, borrowed objects, nested Git checkouts and external symlinks require a separate backup before proceeding. The managed locks do not cover manual Git activity: no out-of-band writer may access those repositories during backup.

Rehearse on a separate admitted guest, or into a **new** directory under the existing guest home, never the live root. Transfer over the existing transport and verify the saved digest:

```sh
devctl exec -- sh -c 'umask 077; set -C; cat > "$HOME/workspaces.tar.gz"' < /Volumes/ENCRYPTED/workspaces.tar.gz
devctl exec -- ws --root /home/agent/restored-workspaces restore /home/agent/workspaces.tar.gz --sha256 EXPECTED_SHA256
devctl exec -- ws --root /home/agent/restored-workspaces repair-all
```

`restore` requires Python with the standard-library tar data filter (use 3.12+). The checksum must come from a **trusted** record. Extraction checks member paths, links and file types; only run Git repair on your own reviewed backup. Compare the restored status (including ignored files), staged and unstaged diffs, refs/reflogs, and stash to the originals before relying on it. Keep the source and backup until verified. No command above replaces the live root. For recovery at identical original paths, rehearse with the separate copy first. In an empty replacement guest, extract a second copy without running repair, then place it at the original path only if that path is absent. Its original pointers already name that path. Verify with Git before starting agents. Do not move the copy whose pointers were rewritten for the rehearsal.

For one independent clone, `devctl archive TASK NEW_FILE` uses the same host and guest idle admission as archive-all. Close all guest writers and host sessions first. Restore it into a new task-sized directory with the same digest verification, then check `git -C NEW_DIRECTORY/checkout fsck --full` and working status. Linked tasks always use `archive-all`.

This archive does not include ordinary guest `~/Developer` checkouts, VM configuration, container volumes, Mac Keychain, or provider history. See [reset and recovery](reset.md#guest-work) before erasing anything. Re-enroll credentials, never copy credential caches. If your backup policy permits conversation logs, separately preserve only Claude project histories, Codex session/archived session histories, and Herdr's saved layouts/snapshots. These can contain sensitive data; retain them privately in encrypted storage and restore to the same guest user and original checkout paths. Do not copy auth files, whole provider config directories, or terminal history by default.

## Retrieve generated files without Git

On the Mac, `devctl pull-file ABSOLUTE_GUEST_PATH NEW_MAC_FILE` copies one regular file without overwriting an existing destination. Pause writes to that file first. `devctl pull-dir ABSOLUTE_GUEST_DIRECTORY NEW_MAC_TGZ` archives a directory only with idle maintenance admission; close guest sessions and writers first. It does not automatically extract. Both print a SHA-256 and leave source untouched. Inspect archives before extracting into a new directory; never execute unreviewed guest-created scripts or Git hooks on the host. These are recovery transfers, not a synchronized filesystem. Use `devctl exec -- ws path TASK` to locate an existing managed checkout. A directory export of a linked worktree is not a self-contained Git backup: use `devctl archive-all` instead.

See [shared workspace mode](shared-workspaces.md) for experimental fresh-guest source sharing. Shared tasks use independent clones rather than linked worktrees; native tools see the same source, and managed runtime caches and live lease locks stay guest-local. Host writers bypass guest leases.
