# Guest workspace setup and usage

`guest-workspace` is an optional task manager inside the isolated Linux VM. It is installed automatically by provisioning; it is not a Mac command or a prerequisite for ordinary Git development.

## Choose a workflow

| Ordinary checkout | Managed workspace |
|---|---|
| Clone under ~/Developer | One independent clone per task |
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
guest-workspace --help
guest-workspace list
```

An empty list is normal on a new guest. The default storage root is ~/.local/share/agent-workspace; no manual directory creation is needed.

## 2. Create a task

Inside Linux, substitute your actual GitHub owner/repository:

```sh
guest-workspace start https://github.com/OWNER/REPO.git feature-one
guest-workspace list
```

Use a unique task name. Optionally add `--ref main` (or a reviewed branch/tag) to select the starting revision. The command prints the checkout path; each task has its own clone.

## 3. Run and develop

Inside Linux:

```sh
guest-workspace run feature-one -- bash
git switch -c feature/task-one
```

Review the project's toolchain and instructions, then start `claude` or `codex` normally. Run project tests, inspect the diff, commit and push your task branch as appropriate. Exit the agent, then exit the leased shell.

A task permits only one leased run at a time. Separate tasks can run concurrently, including in separate guest Herdr panes. To inspect a task from another shell, use the path printed by `guest-workspace list`; that shell is outside its lease and limits. Avoid concurrent writers in a checkout.

Alternatively, from a Mac terminal, after the task exists:

```sh
devctl run feature-one -- claude
```

This refreshes GitHub credentials from Mac Keychain and attaches the terminal to the leased process.

## 4. Inspect, stop and finish

| Command (Linux) | Purpose |
|---|---|
| `guest-workspace list` | Show tasks, states and checkout paths |
| `guest-workspace stop feature-one` | Stop the task's leased processes; save work first |
| `guest-workspace finish feature-one` | Release an idle task and declare its build cache disposable |
| `guest-workspace clean` | Remove eligible released caches after seven days |
| `guest-workspace clean --min-age-days 0` | Remove eligible released caches immediately |

Finish and clean preserve source checkouts. Review, push and back up unpublished work before deleting any checkout yourself. Rootless containers and separate systemd user scopes are outside the task limits and must be stopped separately. All tasks share the fixed VM capacity.

## 5. Archive before reset

Stop the task and close its leased shell. On the Mac:

```sh
devctl archive feature-one /Volumes/ENCRYPTED/feature-one.tar.gz
```

Replace the destination with an existing encrypted backup location and unused filename. Record the printed SHA-256 and verify a restore inside a guest before erasing anything. Managed-task archives exclude disposable caches, credentials and ordinary ~/Developer checkouts; back those checkouts and application data up separately.

See [operating guide](operating-guide.md#control-and-cleanup) for resource and lifecycle details, and [reset and recovery](reset.md#guest-work) for backup requirements.
