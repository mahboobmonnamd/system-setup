# Guest task workspace lifecycle

The guest runs the workspace manager with Python 3.11 or later as the
unprivileged agent account. Its
default data directory is `~/.local/share/agent-workspace`. Use the global
`--root PATH` option before the command to select a different directory. A root
must be on a local filesystem and controlled by the agent account.

| Command | Behavior |
| --- | --- |
| `start REPO TASK [--ref REF]` | Clone into a new independent checkout, without local hardlinks, and print its absolute path. By default Git checks out the repository's default branch. The optional ref uses Git clone branch/tag semantics. Task IDs are unique within the root and use 1–80 ASCII letters, digits, dots, underscores and hyphens, starting with a letter or digit. |
| `run TASK -- COMMAND [ARGS...]` | Run a foreground command from an active checkout while holding an exclusive lease. Pass through its exit status and route supported build and cache outputs into the task's disposable cache. |
| `finish TASK` | Explicitly release a task and declare its managed cache disposable. The command is idempotent and preserves the original release time. A released task cannot run new managed commands. |
| `clean [--min-age-days DAYS]` | Remove disposable caches for released tasks at least seven days old by default. Zero is accepted for immediate cleanup. Skip leased tasks. Preserve every checkout. |
| `list` | Report task IDs, lifecycle status and checkout paths. |

Task directories have separate checkout, metadata and cache paths. A checkout
belongs exclusively to its task and has its own Git object database. The
manager never deletes checkouts, refs, stashes, ignored files, commits, source
or an interrupted checkout. Failed or interrupted provisioning leaves an
incomplete reservation, which can be inspected with `list`. Inspect it and use
a new task ID for a retry. Task commands fail when another managed command holds
that task's lease. Operations on different tasks can proceed concurrently.

A managed command redirects `XDG_CACHE_HOME`, `TMPDIR`, `CARGO_TARGET_DIR`,
`npm_config_cache`, `PIP_CACHE_DIR`, `UV_CACHE_DIR`, `GOCACHE` and
`GOMODCACHE`. Treat these locations as scratch space during the lifetime of a
task. Keep durable outputs and credentials in the checkout or the appropriate
persistent directory. Tools may write additional artifacts inside the checkout,
which are preserved. Run foreground workloads through `run`. Stop all manual
processes and background descendants before using `finish`, since the lease
covers only the managed invocation and its foreground command.

Cleanup uses a task lease, a release snapshot under that lease, and
symlink-resistant recursive removal of the cache directory only. It leaves
unexpected symlinked task paths alone. If a tool creates read-only cache
directories, cleanup restores owner write permission within that cache so it
can remove entries. Failed cleanup can be retried. The guest
disk limit is the overall storage boundary. A scheduled guest job may invoke
`clean` without elevated privileges.

## Retiring a checkout

Finish the task after all processes have exited. Use `list` to find the checkout.
Review `git status --short --untracked-files=all --ignored`, `git stash list`,
`git branch -avv`, `git tag -n` and `git reflog --all` there so local-only
material is visible. Fetch the intended remote and use
`git merge-base --is-ancestor HEAD origin/<integrated-branch>` to check whether
the current HEAD is reachable from that branch. Squash merges and rebases may
need separate verification, and HEAD reachability does not cover other local
refs, reflogs or files.

To reclaim checkout storage, move the entire closed checkout, including its
`.git` directory and all dotfiles, to a durable destination that you control.
For a different filesystem, copy the complete directory, verify file contents
and the Git database at the destination with `git fsck --full`, then remove the
original checkout yourself. After moving the checkout, the released task entry
remains registered as a record and its cache can still be pruned. Use a new
task ID for subsequent work.
