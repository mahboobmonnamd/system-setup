# Development workstation — detailed operating guide

The Mac is a full development machine for the person: native tools, Xcode, VPN, containers and Kubernetes. Autonomous coding agents run in the most contained mode the machine allows. Where local VMs are allowed, that is one bounded Lima VM in which Claude Code, Codex and Herdr run as an unprivileged Linux user. Where they are not, for example on a company laptop that prohibits VMs, agents use their own macOS sandbox with approval prompts, or a company-provided remote environment. [Development modes](development-modes.md) explains the choice and what each mode cannot do.

### VM sizing

On the Mac, `devctl sizing` shows hardware, free space, the recommendation and any existing Lima allocation. For a new guest, `devctl up` uses half of logical CPUs and RAM (capped at 8 CPUs and 16 GiB), and approximately one fifth of the Lima filesystem, rounded up in 20 GiB tiers and bounded to 30–200 GiB. Limited free space can lower the recommendation. The operation must leave 20 GiB free in addition to a new disk allocation or requested capacity increase. A 24 GiB Mac with a 1 TB SSD typically recommends 12 GiB RAM and a 200 GiB disk if at least 220 GiB is free; CPU allocation depends on the model.

- **First creation with overrides:** `devctl up --cpus 4 --memory-gib 10 --disk-gib 60`.
- **Existing guest:** nothing changes on reconnect or normal start. Verify a backup, exit work and run `devctl stop` yourself. Run `devctl resize --auto` or specify only the values you want, e.g. `devctl resize --memory-gib 12 --disk-gib 90`. Inspect `devctl sizing`, then explicitly run `devctl up`.
- **Rollback:** CPU and RAM can be changed back while stopped. Disk growth is not reversible in place; restore a verified backup into a separate guest if you need a smaller disk. After growth, verify usable filesystem space inside Linux (`df -h /`), not just the configured disk cap.

These commands use Lima's resource flags only; they do not change mounts, networking, accounts, or credentials.

**Before erasing a Mac**, complete the [backup and recovery checklist](reset.md).

## Install after reset

1. Complete Setup Assistant, install macOS updates and enable FileVault. Keep the recovery key accessible from another device. A separate administrator and a standard daily-use account reduce the reach of personal desktop applications. Install the Command Line Tools with `xcode-select --install` and finish the macOS dialog before using Git.
2. Clone this repository from its HTTPS GitHub URL into a directory you own. Check out the reviewed commit you intend to install. Use native ARM Terminal, including for Homebrew installation.
3. Check that the revision contains an executable `scripts/devctl` before running the following commands. Revisions predating the VM install the historical full host profile. Homebrew's first installation may request a human administrator. Subsequent guest sessions do not need macOS sudo.

Every Mac, including one that may not run VMs:

```sh
make bootstrap
make host-config
make dotfiles
make dev
make work        # or: make personal
```

Then, only where local VMs are allowed, the isolated agent guest:

```sh
softwareupdate --install-rosetta --agree-to-license   # once, as an administrator, if Rosetta is missing
make vm
./scripts/devctl up
./scripts/devctl qualify
./scripts/devctl shell
```

Without the guest, merge [`agents/claude-settings.json`](../agents/claude-settings.json) or [`agents/codex-config.toml`](../agents/codex-config.toml) into the agent's user settings before its first host session; see [sandboxed host agents](development-modes.md#sandboxed-host-agents). That mode is weaker than the guest: the agent runs as you and can read most of your home directory. Use it only with nothing more sensitive than the repository on the Mac.

`make bootstrap` can be rerun. The Ubuntu image, Claude Code and Herdr binaries are pinned by digest; the complete Codex package is version-pinned and verified against official release metadata and checksum manifest at provisioning; Claude Code self-updates are disabled in the guest, so upgrades are reviewed changes to `vm/provision.sh`. Homebrew dependencies, Ubuntu security packages and signed ARM64 Google Chrome Stable follow their repositories. Record the repository commit, Lima version and guest package versions when reproducing a specific build. Project toolchains and dependency locks belong to the project.

The guest's size is set in [`vm/lima.yaml`](../vm/lima.yaml). A changed template applies to a newly created guest only; archive your tasks before replacing one.

`make host-config` is a separate target because it renames existing terminal settings, but treat it as required before the first agent session. It links settings that tell cmux to deny reads of the Mac clipboard and ask before writes ([limits](#terminal-clipboard)). Without them cmux lets terminal output, including a guest's, write to the clipboard under Ghostty's defaults. It fails and names the file if another Ghostty-format config would re-allow clipboard access. Other terminals need equivalent settings.

Host additions are separate, explicit targets:

| Command | Adds |
|---|---|
| `make dev` | Human-operated tools: mise, uv, linters, utilities, lazydocker, dive, Kubernetes tools. The Docker engine and CLIs come from the profile. |
| `make vm` | Lima, for the isolated guest. Skip it where company policy restricts VMs. |
| `make host-config` | Links the tracked cmux and Herdr settings and the Ghostty-format terminal settings cmux reads, including its clipboard rules (existing files are renamed), and adds the [agent instructions](#agent-instructions). |
| `make dotfiles` | Shell tools in `brew/Brewfile.shell` plus the terminal [dotfiles](../DOTFILES.md). |
| `make personal` | Personal Mac only: Bitwarden, Brave, Obsidian, OrbStack (the Docker engine, with its docker, compose and buildx) and backup/secret tools, plus OpenTofu. |
| `make work` | Company laptop only. Terraform is installed; Colima with the Docker CLI, Compose and Buildx, and the other applications, stay commented until approved, because Colima also runs a VM. |

Run only one of `make work` or `make personal` on a Mac. [Application decisions](applications.md) records the business-use check and what was dropped.

## Agent instructions

`make host-config` installs the same working rules for Claude Code and Codex on the Mac, and `devctl up` installs them in the guest. Sources are in [`agents/global`](../agents/global); no credentials or personal details belong there.

| | Claude Code | Codex |
|---|---|---|
| Shared rules | `~/.claude/rules/system-setup.md` | a marked block in `~/.codex/AGENTS.md`; your own text around it is kept |
| Role agents | `~/.claude/agents/{architect,implementer,reader}.md`: `opus`, `sonnet`, `haiku` | `~/.codex/agents/{architect,implementer,reader}.toml`: `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6-luna` |
| Delegation | Claude picks an agent from its description; not guaranteed | Codex starts an agent only when you ask or an instruction says to, as the shared rules do; not guaranteed |
| Main session model | yours; `/model opusplan` plans with Opus and implements with Sonnet | yours; `/model` or `model` in `config.toml` |

To keep your own version of an installed file, delete its `managed by system-setup` line; later runs leave it alone. Settings files and `CLAUDE.md` are never touched. A project's `CLAUDE.md` or `AGENTS.md` adds to these rules. If your account lacks one of the Codex models, edit that agent file, or the source here. Check what loaded with `/context` and `/agents` in Claude Code, or `codex debug prompt-input` for Codex.

## Daily use

`devshell` starts or creates the managed VM when necessary, applies current provisioning when idle, checks admission, refreshes credentials and opens Linux. Multiple ready sessions may coexist; an update requires existing host guest connections to close. `devup` remains available for startup without a shell. No active session is automatically terminated.

Ordinary development can use `mkdir -p ~/Developer`, `git clone` and Herdr directly. Prefer registered worktree tasks for autonomous development; see the [workspace guide](guest-workspace.md) for registration, short `ws` commands and linked-worktree backup limitations. The legacy independent-clone workflow below remains supported for single-task archives and resource management. Plain clones are outside its limits and cleanup.

Open cmux and create one tab per body of work. In the tab, enter the guest and start Herdr there, so Herdr sees the agents, keeps their panes running after the tab closes, and reports which one needs input.

```sh
./scripts/devctl shell
```

```sh
herdr --session work
```

In each Herdr pane (prefix `Ctrl-b`; `Ctrl-b ?` lists the keys) give an agent its own task checkout. Use a new task name each time.

```sh
guest-workspace start https://github.com/OWNER/REPO.git feature-one
```

```sh
guest-workspace run feature-one -- bash
```

A task holds one leased command at a time, so a second `guest-workspace run` on the same task reports it busy. To watch an agent's work from another pane, open a plain guest shell and `cd` to the checkout path `guest-workspace list` prints; that shell is outside the task's scope and limits.

Inside the leased shell, create a branch and start either agent with broad permissions. The VM is the security boundary, so both may run without approval prompts:

```sh
claude --dangerously-skip-permissions
```

```sh
codex --dangerously-bypass-approvals-and-sandbox
```

Those flags give the agent everything the guest `agent` account can reach: every task checkout, the enrolled provider and Git credentials, and public HTTPS. Omit them for a repository you trust less; `codex --sandbox workspace-write --add-dir "$(dirname "$XDG_CACHE_HOME")"` still works.

A single agent can also be started straight from a host tab, without guest Herdr. It stops if that terminal is closed.

```sh
./scripts/devctl run feature-one -- claude
```

For batch commands use `./scripts/devctl exec -- COMMAND ARG...`; stdin and stdout carry binary data unchanged.

## Accounts inside the guest

Enroll dedicated, revocable credentials after `qualify` passes. Never copy a host credentials directory into the guest.

- Claude Code: run `claude auth login`, open the printed URL on the Mac and paste the code back. For an API-billed project export a scoped `ANTHROPIC_API_KEY` instead.
- Codex: `codex login --device-auth`, or pipe a scoped key to `codex login --with-api-key`. Verify with `codex login status`.
- Git: set `git config --global user.name` and `user.email` in the guest. Use HTTPS with an expiring fine-grained token limited to the selected repository (Contents read to clone, write to push a task branch), stored on the Mac using `devctl credentials setup OWNER` for each resource owner. Existing users assign their original token using `devctl credentials migrate OWNER`; this does not need token re-entry. Each `devshell`, `devctl reconnect` or `devctl run` refreshes owner-specific, seven-day memory-only caches via stdin. Git routes HTTPS requests by owner; gh uses `DEVBOX_GITHUB_OWNER=OWNER`, an explicit `--repo OWNER/REPO`, or the current origin. For API commands targeting a different owner from the current repository, select that owner explicitly. When the cache expires, run `devctl credentials refresh` on the Mac without interrupting agents. For a one-time override use `--cache-hours HOURS` (1–720); normal reconnects restore the default. This does not extend the GitHub PAT expiry. `devctl credentials clear` clears all guest caches, not the Keychain. All agents sharing the guest account can retrieve all provisioned tokens. Avoid `credential.helper store`, tokens in remote URLs and organization-wide access. [GitHub token management](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

Use one guest for repositories allowed to share data and credentials. Review changes from the trusted account; branch protection, independent review and deployment approval are server-side settings.

A guest keeps the Herdr settings it was first given, so a later change to the tracked file does not reach it. To replace them, keeping the old file as a backup:

```sh
./scripts/devctl exec -- bash -c 'cp ~/.config/herdr/config.toml ~/.config/herdr/config.toml.bak && cat > ~/.config/herdr/config.toml' < stow/herdr/.config/herdr/config.toml
```

A Herdr already running in the guest switches over after `herdr server reload-config` there.

## Terminal clipboard

Terminal output from a guest or a remote machine is untrusted. The tracked settings tell cmux to deny reads of the Mac clipboard and ask before writes. In the daily flow, Herdr runs in the guest and hands a write to cmux. Whether cmux enforces these two settings has not been verified by a recorded test: after setup, check that a copy from a guest Herdr pane makes cmux ask, and treat the clipboard as writable if it does not.

Herdr on the Mac is different: version 0.9.5 writes the Mac clipboard itself for any program in a pane, without asking, and has no setting to stop it (it refused reads when tested on 2026-12-04). So never enter the guest, `ssh` or run an agent from a Herdr pane on the Mac; use a plain cmux tab. The cmux palette action "Start Herdr" is for your own local terminal work only. Anything running as your user can also call `pbcopy` directly, which no terminal setting covers.

A mouse drag in Herdr only selects. Holding Shift while dragging should let cmux make the selection itself, so Cmd+C copies without a prompt.

## Worktree and storage discipline

Keep human-operated projects under `~/Developer` on the Mac. The isolated guest keeps its own source. A new guest created explicitly in [shared mode](shared-workspaces.md) sees the Mac’s `~/Developer/Developer-vm` directory (as `~/Developer` in the guest) and stores managed checkouts under `.devbox-workspaces`.

Within an assigned checkout, prefer a single writer and create additional
linked worktrees only for necessary parallel work. Use the visible worktrees/
directory, excluded locally from Git, not agent-specific hidden directories.
The installed agent instructions describe the safe removal checks. They are
advisory: neither built-in agent worktree placement nor automatic retirement
is enforced by the task manager. Do not enable unattended source deletion.

Run `make health` on the Mac for a read-only disk and worktree inventory.
Use `make guide` for the seven-day terminal exercises.

## Inspect the managed Lima VM (Mac terminal)

Use `devctl status` for routine inspection and `devup`, `devshell`, and `devctl stop` for lifecycle operations. The managed instance is named `agent` and lives under `~/.devbox/lima/agent`, not the default `~/.lima` directory. `lima list` is not the instance-list command.

On the Mac, the managed Zsh exports set `LIMA_HOME="$HOME/.devbox/lima"` when that directory exists and `LIMA_HOME` is not already set, so a plain `limactl list` (or `devlist`) shows the guest. To use another Lima home, set `LIMA_HOME` in `env.local.zsh`. Scripts and non-interactive shells do not load these exports.

For read-only troubleshooting from a plain Mac terminal:

```sh
limactl list
ls -lah "$HOME/.devbox/lima/agent"
du -sh "$HOME/.devbox"
```

`devctl` ignores this variable and uses its own fixed environment. Use `limactl` only to inspect: do not create a default instance to fix an empty list, and do not start, stop, edit or open a shell on the guest with `limactl`, which bypasses `devctl`'s checks. The wrapper also supplies a dedicated host-side `HOME` and controls provisioning. Inside `devshell`, `~` refers to the Linux user's home, not the Mac home. Exit the guest before running the host inspection commands; `exit` leaves the VM running. Use `devctl qualify` to check the guest contract; a running instance alone does not establish isolation.

## Control and cleanup

| Need | Command |
|---|---|
| What exists and what is running | `guest-workspace list` (guest) |
| Disk use and state | `./scripts/devctl status` |
| Kill every process of one task | `guest-workspace stop TASK` |
| Kill everything, including open sessions | `./scripts/devctl stop --force` |
| Release a finished task | `guest-workspace finish TASK` |
| Reclaim released build caches now | `guest-workspace clean --min-age-days 0` (otherwise daily, after seven days) |
| Copy a closed task to the Mac | `./scripts/devctl archive TASK NEW-FILE.tar.gz` |

Nothing deletes a checkout for you. For linked worktrees, use Git's worktree removal after verifying all work is saved; never remove the shared repository while dependent checkouts exist. `devctl archive` supports independent clones only and refuses linked worktrees; back up their common repository and all linked trees together. `finish` releases a task and `clean` removes only its build cache; the source stays. When you are sure a checkout is no longer needed, delete its directory yourself in a guest shell, using the path `guest-workspace list` prints. `finish` and `clean` refuse while the cache holds a directory with a `.git` file, such as a linked worktree, because it may hold work.

Each task run is limited to 75% of guest memory and 8192 processes.

Rootless containers, and anything an agent starts with `systemd-run --user`, run outside the task scope, so `guest-workspace stop` does not end them and the 75% limit does not cover them: stop containers with `podman stop`. Their combined limit is the guest itself, and `./scripts/devctl stop --force` ends everything. Dangling images older than a week are pruned weekly; check the rest with `podman system df`. Persistent volumes can hold unique data.

The VM has Git, C build tools, Python, rootless Podman as its only container engine, and the `docker` CLI and Compose pointed at that Podman. linux/arm64 runs natively and linux/amd64 through Rosetta; build both with `podman build --platform linux/amd64,linux/arm64 --manifest NAME .` (the guest has no Buildx). `docker compose build` also works for both: Compose starts one BuildKit container, `buildx_buildkit_devbox`, pulled unpinned from Docker Hub (about 250 MB). It keeps running outside any task; remove it with `podman rm -f buildx_buildkit_devbox`. Do not set `DOCKER_BUILDKIT=0`: that builder ignores `platform`. Rosetta lacks some x86 instructions (AVX-512 among them), so a program built for them fails there: use a remote amd64 runner. For Rust, Go or Node, use the project's reviewed, versioned toolchain or container in the guest. The guest cannot reach a VPN, internal DNS or private registries, and has no macOS SDK: do that work natively. Keep signing in a human-approved release workflow.

Ordinary `./scripts/devctl stop` shuts down the idle guest and refuses active workloads or open managed sessions. If an update blocks new connections while detached work prevents maintenance, see [devctl recover — Maintenance blockers](maintenance-recovery.md). Retry interrupted provisioning with `./scripts/devctl up` when idle. The guest is rebuildable: keep source on its remote or in task archives. The [reset runbook](reset.md) covers recovery.

## Design and operating records

- [Development modes: native, isolated, sandboxed host and remote](development-modes.md)
- [Why the isolated guest is built this way](isolated-development.md) and the [guest security contract](../vm/SPEC.md)
- [Reset and recovery runbook](reset.md)
- [Application decisions](applications.md) and [host dotfiles](../DOTFILES.md)
