# system-setup

A terminal-first Apple Silicon Mac setup for human development and isolated AI coding agents. Use cmux, Herdr, Git and reproducible dotfiles. Claude Code and Codex run in an optional Linux VM, not on the Mac.

## 1. Install

Install macOS updates, enable FileVault and install Command Line Tools:

```sh
xcode-select --install
```

On macOS 26+, the common host profile includes [LockMyKeyboard](https://github.com/mahboobmonnamd/lock-my-keyboard). Review its unsigned release and follow its explicit cask-trust instructions before `make bootstrap`; obtain employer approval on work Macs.

After the installer finishes:

```sh
mkdir -p ~/Developer
cd ~/Developer
git clone https://github.com/mahboobmonnamd/system-setup.git
cd system-setup
make bootstrap
eval "$(/opt/homebrew/bin/brew shellenv)"
make host-config
make dotfiles
make dev
make personal  # OR make work (company-approved software only)
make macos
exec zsh -l
```

Use a reviewed revision. Personal installs OrbStack and OpenTofu; work installs Terraform, with optional company-approved applications. No package is automatically uninstalled. See [application choices](docs/applications.md) and [reset/recovery](docs/reset.md).

## 2. Git on Mac

```sh
make stow PACKAGES=ssh
./scripts/git_setup.sh personal
```

Upload the generated **public** SSH key for authentication and signing on GitHub. Switch your repository remote to its SSH URL, check `git whoami`, then optionally authenticate `gh auth login --git-protocol ssh`. See the [Git guide](docs/guide/git.html).

## 3. Isolated AI development (optional)

Requires permission to run VMs, Rosetta and at least 40 GiB free. Guest: 4 CPUs, 8 GiB RAM, 30 GiB disk.

```sh
softwareupdate --install-rosetta --agree-to-license
make vm
devshell
exit
devqualify
```

Stop if qualification fails. Create a [fine-grained GitHub token](https://github.com/settings/personal-access-tokens/new) for selected repositories only, with Contents read/write and Pull requests read/write as needed. On the Mac:

```sh
devctl credentials setup OWNER
devshell
```

Inside Linux, configure Git authorship and sign into the agents you use:

```sh
git config --global user.name "Your Name"
git config --global user.email "Your GitHub email"
claude auth login
codex login --device-auth
DEVBOX_GITHUB_OWNER=OWNER gh auth status
exit
```

Replace OWNER with the GitHub resource owner; repeat setup for each personal account or organization. Existing single-token users run `devctl credentials migrate OWNER` once instead of re-entering their token. Tokens are saved in Mac Keychain and copied via stdin into owner-specific eight-hour guest caches on entry. Git selects by repository URL; gh selects by `--repo`, origin or explicit `DEVBOX_GITHUB_OWNER`. Outside a repo specify the owner. `devctl credentials list` shows owners only; `devctl credentials clear` clears guest caches. All agents sharing the guest account can retrieve all provisioned tokens. Review cloud GitHub App access separately and protect main branches.

## 4. Daily development

From a plain cmux tab on the Mac:

```sh
devshell
```

Inside Linux:

```sh
herdr --session development
mkdir -p ~/Developer
cd ~/Developer
git clone https://github.com/OWNER/REPO.git
cd REPO
git switch -c feature/task-one
claude  # or codex
```

Claude defaults to opusplan (Opus in plan mode, Sonnet for execution); the Haiku reader subagent handles delegated reading. Codex roles use Astra for complex decisions, Sol for implementation and Luna for focused reading. Delegation is advisory and model availability depends on your account.

Use separate Herdr panes for separate tasks. Press Ctrl-b then ? for help. For autonomous jobs requiring task resource limits and cache cleanup, optionally use `guest-workspace` (see the operating guide). Exit the agent and leased shell before releasing a managed task:

```sh
guest-workspace finish task-one
guest-workspace clean --min-age-days 0
```

Cleanup removes released caches, not source checkouts. Preserve and review work before deleting source. Use standard agent permissions first.

## 5. Useful commands

See [light shell, cloud sessions and UI testing](docs/agent-workflow.md) for the interactive guest Zsh profile, mise, clipboard tests and macOS shortcuts.

| Command | Purpose |
|---|---|
| `make guide` | Terminal learning exercises |
| `make health` | Read-only storage and worktree inventory |
| `make macos` | System preferences and manual security checklist |
| `devstatus` | VM readiness and storage |
| `devup` | Start/update without opening a shell (optional) |
| `devctl logs` | Recent provisioning diagnostics |
| `devqualify` | Security checks |
| `devctl stop` | Stop guest after closing sessions |

After updating this repository, run `make host-config`, reload Zsh, and enter `devshell` to apply guest provisioning changes. Close existing guest connections first if an update is needed. Do not discard dirty local files.

## Read before running autonomous agents

- [Operating guide](docs/operating-guide.md): agent roles, Git, containers, worktrees, recovery and clipboard limitations.
- [Development modes](docs/development-modes.md): alternatives when VMs are prohibited.
- [Isolation contract](vm/SPEC.md): shared guest account, restricted network, no host mounts.
- [Dotfiles](DOTFILES.md) and [application choices](docs/applications.md).
- [Reset and recovery](docs/reset.md).

Use a plain cmux tab for guest access, not host Herdr; clipboard protection must be verified on your Mac. Never commit credentials or personal identity files.
