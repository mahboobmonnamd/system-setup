# Development workstation

Keep personal applications, credentials and signing on macOS. Run coding agents, builds and project dependencies as an unprivileged Linux user in one bounded Lima VM. The default host uses Terminal, Xcode Command Line Tools, native Homebrew and Lima. The standard VM uses four CPUs, 8 GiB RAM and a 30 GiB root disk; the available small and large presets are bounded by six CPUs, 12 GiB RAM and a 40 GiB root disk. Startup requires 65 GiB of available host storage.

**Before erasing a Mac**, complete the [backup and recovery checklist](docs/reset.md) and review the [acceptance evidence](docs/validation.md).

## Install after reset

1. Complete Setup Assistant, install macOS updates and enable FileVault. Keep the recovery key accessible from another device. A separate administrator and a standard daily-use account reduce the reach of personal desktop applications. Install the Command Line Tools with `xcode-select --install` and finish the macOS dialog before using Git.
2. Clone this repository from its HTTPS GitHub URL into a directory you own. Check out the reviewed commit you intend to install. Use native ARM Terminal, including for Homebrew installation.
3. Check that the revision contains an executable `scripts/devctl` before running the following commands. Revisions predating the VM install the historical full host profile. Homebrew's first installation may request a human administrator. Subsequent guest sessions do not need macOS sudo.

```sh
make bootstrap
./scripts/devctl configure standard
./scripts/devctl up
./scripts/devctl qualify
./scripts/devctl shell
```

`make bootstrap` can be rerun. The Ubuntu image and Codex binary are pinned by digest. Homebrew dependencies and Ubuntu security packages follow their repositories. Record the repository commit, Lima version and guest package versions when reproducing a specific build. Project toolchains and dependency locks belong to the project.

Choose `small`, `standard` or `large` with `./scripts/devctl configure PROFILE`. Run it before first boot to set the initial resources, or stop the guest first to migrate its CPU and memory settings. Disk growth is capped at 40 GiB inside the fixed 48 GiB image; Lima does not safely shrink a primary disk. Back up the stopped image before selecting a preset that grows it. The 65 GiB host free-space check remains the same for each profile.

## Daily use

Inside the **guest**, create a task from an HTTPS repository and start the agent in its checkout. Use a new task name each time.

```sh
guest-workspace start https://github.com/OWNER/REPO.git feature-one
guest-workspace run feature-one -- git switch -c feature-one
guest-workspace run feature-one -- codex
guest-workspace run feature-one -- git status --short
guest-workspace list
```

For an unattended task, open a leased shell with `guest-workspace run feature-one -- bash`. Inside it, the following command lets Codex edit the checkout and use the task cache without requesting interactive approval. Supply a concrete task in the quoted argument. Exit the leased shell before finishing the task.

```sh
codex -a never exec --sandbox workspace-write --add-dir "$(dirname "$XDG_CACHE_HOME")" \
  'Run the project tests, fix the failing case, and report the changes.'
```

Use one guest for repositories allowed to share data and credentials. Enroll a dedicated model-provider project/account with usage controls inside the guest. Run `codex login --device-auth` with the dedicated account, or provide its scoped API key through `codex login --with-api-key` on standard input. Verify with `codex login status`. Avoid pasting secrets into shell commands or copying a personal CLI credentials directory. Run version control through HTTPS. For private source, issue an expiring fine-grained token limited to the selected repository, with Contents read for clone or Contents write for a task branch. Enter it at Git's password prompt. Avoid `credential.helper store`, tokens in remotes and organization-wide access. Review changes through GitHub from the trusted account. Branch protection, independent review and deployment approval are server-side settings. [GitHub token management](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

The default host bundle installs cmux and Herdr alongside Lima. Start cmux and use one Herdr session per task. In each pane run `./scripts/devctl shell` for an interactive guest, then use `guest-workspace run feature-one -- codex`. For a batch command use `./scripts/devctl exec -- COMMAND ARG...`; stdin and stdout support binary transfers. The VM has Git, C build tools, Python, and rootless Podman. For a project using Rust, Go or Node, use its reviewed, versioned toolchain/container in the guest. Native Xcode/macOS tests need a separate Mac or a macOS CI runner. Keep signing in a human-approved release workflow.

Stop foreground and background jobs, push or recover valuable output, then run `guest-workspace finish feature-one`. The guest timer reclaims released task caches after seven days. Use `guest-workspace clean --min-age-days 0` to reclaim released caches immediately. Each checkout keeps its own Git database, reflogs, stash, ignored and untracked files. Follow the [retirement procedure](docs/spec-workspace.md#retiring-a-checkout) to reclaim source storage after verifying recovery. Task clones cost more space than linked worktrees but can be archived independently. For a long-running service or container, stop it before finishing the task. Check rootless container storage with `podman system df`; remove named disposable images/containers after review. Persistent volumes can contain unique data.

Exit the guest and run `./scripts/devctl stop` to shut down and detach its disk. `./scripts/devctl status` reports lifecycle state, selected resources and visible storage use while attached. Retry interrupted package provisioning with `./scripts/devctl up`. Stop and back up the disk before changing image templates. The [reset runbook](docs/reset.md) covers low-space recovery.

## Design and operating records

- [Existing setup and PR #12 audit](docs/setup-audit.md)
- [Architecture decision and alternative designs](docs/isolated-development.md)
- [Host resource and admission contract](docs/spec-host.md), [guest security contract](vm/SPEC.md), and [workspace lifecycle](docs/spec-workspace.md)
- [Validation results and outstanding gates](docs/validation.md)
- [Historical host profiles and dotfiles](LEGACY.md). These opt-in profiles install broader applications and host integrations.
