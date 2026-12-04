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
| `list` | Report task IDs, lifecycle status (with `,running` while processes exist) and checkout paths. |
| `stop TASK` | Stop every process in the task's systemd scopes: SIGTERM, then SIGKILL after ten seconds. |
| `export TASK` | Stream a gzip tar of the checkout and any files beside it, without the cache, while holding the lease. Refused while processes run, or when a linked worktree, `core.worktree`, borrowed objects or the Git directory would fall outside the archive. `finish`, `clean` and `remove` also refuse while any directory with a `.git` file (a linked worktree, a separate Git directory or a submodule checkout) sits in the task's disposable storage. Worktrees are found from Git's own records in `.git/worktrees`, not by running Git, so a damaged repository cannot hide one, and unreadable records refuse. |
| `remove TASK [--discard-ignored] [--discard-reflog]` | Delete a released task only after fetching `origin` shows the checkout holds no unique work. Hooks, local Git config (aliases, extra remotes) and `.git/info` are not checked and are deleted with it. |

Task directories have separate checkout, metadata and cache paths. A checkout
belongs exclusively to its task and has its own Git object database. Only
`remove` deletes a checkout, under the checks below. Nothing deletes an
interrupted checkout. Failed or interrupted provisioning leaves an
incomplete reservation, which can be inspected with `list`. A task-named directory with none of the files `start` creates is listed as `unmanaged`, not incomplete. Inspect it and use
a new task ID for a retry. `list` also shows any entry in the managed root that
is not a task, as `unmanaged`, and the directory an interrupted `remove` leaves,
as `interrupted-removal`. Only `remove` creates that directory, after its checks
pass, so `clean` finishes deleting it. Checkouts outside the managed root are not
discovered; `devctl status` reports total guest disk use. Task commands fail when another managed command holds
that task's lease. Operations on different tasks can proceed concurrently.

Each scope is limited to 75% of guest memory and 8192 processes. When a task
path would make Unix socket names too long, `TMPDIR` is a private
`/tmp/aw-UID-HASH` directory that cleanup removes with the cache. Terminal
interrupts are left to the command to handle.

A managed command redirects `XDG_CACHE_HOME`, `TMPDIR`, `CARGO_TARGET_DIR`,
`npm_config_cache`, `PIP_CACHE_DIR`, `UV_CACHE_DIR`, `GOCACHE` and
`GOMODCACHE`. Treat these locations as scratch space during the lifetime of a
task. Keep durable outputs and credentials in the checkout or the appropriate
persistent directory. Tools may write additional artifacts inside the checkout,
which are preserved. Run workloads through `run`. Each run is placed in its own
systemd user scope, so background descendants stay visible: `finish`, `export`
and `remove` refuse while any remain, cleanup skips the task, and `stop` ends
them. Processes that move themselves elsewhere, notably rootless containers and
user services, are outside the scope and must be stopped separately. Without a
systemd user manager, only the lease applies.

Cleanup uses a task lease, a release snapshot under that lease, and
symlink-resistant recursive removal of the cache directory only. It leaves
unexpected symlinked task paths alone. If a tool creates read-only cache
directories, cleanup restores owner write permission within that cache so it
can remove entries. Failed cleanup can be retried. The guest
disk limit is the overall storage boundary. A scheduled guest job may invoke
`clean` without elevated privileges.

## Retiring a checkout

Finish the task, then run `guest-workspace remove TASK`. It deletes the task
only when all of these hold: `origin` is an HTTPS or SSH URL and can be fetched;
nothing sits beside the checkout except the cache; the working tree is the
checkout itself, with no modified, untracked or ignored files, no nested
repository, no unfinished rebase, merge or bisect, and no index entries marked
assume-unchanged or skip-worktree; every ref names a commit; the stash is empty; every
commit reachable from any ref or reflog is reachable from a branch just fetched
from `origin`; every local tag exists there with the same object; and there are
no submodule, LFS or linked-worktree directories. Otherwise it names the first
failed check and changes nothing but remote-tracking refs. `--discard-ignored`
and `--discard-reflog` waive exactly those two checks. Squash or rebase merges
whose original branch was deleted count as unpublished.

The check protects against forgetting, not against a hostile process in the same
account, which can already delete or rewrite anything there. It cannot judge
whether `origin` itself is backed up, and it does not preserve loose objects
that no ref or reflog names.

When removal is refused and the work is still wanted, copy it out with
`devctl archive TASK NEW-FILE.tar.gz`. The host file is created owner-only,
never overwrites, is read back to verify gzip integrity and is not unpacked.
Treat it as untrusted and sensitive; restore it inside a guest. After verifying
the restore you may delete the task directory yourself.
