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

Inside Linux, substitute your actual GitHub owner/repository:

```sh
ws register project https://github.com/OWNER/REPO.git
ws repos
ws start project feature-one
ws start project review-one --ref main
ws list
```

Registration downloads Git objects once into the hidden `.repositories` directory under the workspace root. Each registered task fetches updates, creates a linked checkout and a unique `workspace/TASK` branch. Use `--ref` to select a branch, tag or commit; for independent review select the exact reviewed commit. Without it the registered origin's default branch is used. Worktrees share refs, Git config, objects and stash, but not working files or task caches. Use `ws start project isolated-task --clone` for an independent clone. Existing URL/path-based `guest-workspace start URL TASK` invocations remain independent clones for compatibility. Existing tasks require no migration. Do not remove the registered repository while worktrees depend on it.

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
| `ws finish feature-one` | Release an idle task and declare its build cache disposable |
| `ws clean` | Remove eligible released caches after seven days |
| `ws clean --min-age-days 0` | Remove eligible released caches immediately |

Finish and clean preserve source checkouts. Review, push and back up unpublished work before deleting any checkout yourself. Rootless containers and separate systemd user scopes are outside the task limits and must be stopped separately. All tasks share the fixed VM capacity.

## 5. Archive before reset — important limitation

For an independent clone, stop the task and close its leased shell. On the Mac:

```sh
devctl archive feature-one /Volumes/ENCRYPTED/feature-one.tar.gz
```

Replace the destination with an existing encrypted backup location and unused filename. Record the printed SHA-256 and verify a restore inside a guest before erasing anything. Managed-task archives exclude disposable caches, credentials and ordinary ~/Developer checkouts; back those checkouts and application data up separately.

**Linked worktrees:** the current single-task archive deliberately refuses linked checkouts because their Git metadata and objects are outside the task directory. Before resetting, stop every task and preserve the entire shared Git repository and all associated linked checkouts together, including unpublished, untracked and ignored data. Verify a restore with Git worktree repair and fsck. Until a verified shared-repository backup is available, use independent clones for tasks requiring single-task archives; do not erase the Mac or delete shared repository data. See [reset and recovery](reset.md#guest-work).

See [operating guide](operating-guide.md#control-and-cleanup) for resource and lifecycle details, and [reset and recovery](reset.md#guest-work) for backup requirements.
