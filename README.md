# system-setup

Terminal-first Apple Silicon Mac setup for human development and isolated AI coding agents. This README is the installation checklist; follow it in order on a clean Mac. The default is a native Mac for people and an optional isolated Linux guest for autonomous agents. Native iOS/macOS tools are optional when needed.

## 0. Before erasing an existing Mac — mandatory

**Do not erase until you have verified a real backup and restore.** This repository installs tools and settings, not your files, credentials or databases.

- [ ] Record the reviewed setup commit, personal/work profile and any local-only configuration. Check the setup checkout itself for dirty, ignored and untracked files.
- [ ] Save all host AND guest repositories, unpushed commits, worktrees, stashes and untracked/ignored files. Push what you can; back up the rest. Guest `~/Developer` is not on the Mac. Managed-task archives do not include ordinary guest checkouts.
- [ ] Export databases and container volumes, documents, Obsidian vaults and other application data to an encrypted external backup. Verify an actual restore to another location.
- [ ] Verify access from another device to Apple Account, GitHub, password manager, MFA/recovery codes, Claude and ChatGPT. Keep backup passwords and required signing identities independently recoverable; revoke/reissue lost agent credentials.
- [ ] Follow [reset and recovery](docs/reset.md), including guest export and restore verification. Keep the backup disconnected during installation.

Use only a reviewed, merged revision of this repository. While PR #13 is open, a normal clone of main does **not** contain the new setup. Do not erase relying on an unmerged branch or green CI alone.

## 1. Clean Mac prerequisites

Complete Setup Assistant, install macOS updates, enable FileVault, and sign in to your password manager/account as needed. Open Apple's Terminal (cmux is not installed yet). Install Command Line Tools:

```sh
xcode-select --install
```

Wait for the installer to finish; verify `xcode-select -p` and `git --version`. Use a native ARM64 terminal, not a Rosetta shell.

On macOS 26+, the host profile includes [LockMyKeyboard](https://github.com/mahboobmonnamd/lock-my-keyboard). Review its unsigned release and follow its explicit cask-trust instructions before bootstrap; do not disable Gatekeeper globally. Work Macs need employer approval for applications and VMs.

## 2. Install Mac tools and settings

Run each step successfully before proceeding. For a private repository, authenticate the initial HTTPS clone using a scoped credential or create/register an SSH key first; never embed tokens in URLs.

```sh
mkdir -p ~/Developer
cd ~/Developer
git clone https://github.com/mahboobmonnamd/system-setup.git
cd system-setup
git rev-parse HEAD
make bootstrap
eval "$(/opt/homebrew/bin/brew shellenv)"
make host-config
make dotfiles
make dev
make personal
make macos
exec zsh -l
```

Use `make work` **instead of** `make personal` on an approved company Mac. Personal installs OrbStack, Loop, Brave, Bitwarden, Obsidian, OpenTofu and backup tools; work installs Terraform and leaves other applications/containers opt-in. Homebrew and Ubuntu packages follow their repositories; this is repeatable setup, not a byte-identical snapshot.

Open cmux from Applications; use a plain cmux tab for guest access (never a host Herdr pane). Verify light appearance, font, blue underlined suggestions, MAC prompt and separator. On a personal Mac open OrbStack once and complete its setup, open Loop and grant only its required Accessibility permission, and sign into the applications you use. Restore documents selectively, not old system settings wholesale. Review the manual checklist printed by `make macos` (firewall, FileVault, security updates, lock screen, sharing, login items). Log out/in if needed. Optional Touch ID for sudo: `make touchid`. On personal Macs with macOS Tahoe 26.1 or later, set System Settings → Spotlight → Clipboard history to 7 days. This is a manual preference, not a guest clipboard permission. Avoid retaining secrets; clear clipboard history after accidental sensitive copies. On work Macs follow employer retention policy.

```sh
brew --version
mise --version
git --version
nvim --version | head -n 1
make check PROFILE=personal
```

Substitute PROFILE=work as appropriate. The check is a read-only inventory, not a security qualification. For Node-based development use the project's reviewed mise configuration (`mise install`); optionally set a user default with `mise use --global node@24`. Repeat runtime installation separately in Linux when needed.

## 3. Git on Mac

```sh
make stow PACKAGES=ssh
./scripts/git_setup.sh personal
```

Enter your name/email and choose a key passphrase. Register the displayed **public** key twice at https://github.com/settings/ssh/new (Authentication and Signing). Never upload the private key. For work use the work profile and its SSH host alias instead. Switch this checkout to the appropriate SSH remote (personal example):

```sh
git remote set-url origin git@github.com:mahboobmonnamd/system-setup.git
git whoami
git fetch origin
gh auth login --git-protocol ssh
```

Host gh login is optional for CLI PR work. Check identity in each repository before committing. See [Git guide](docs/guide/git.html).

## 4. Isolated Linux agents (optional)

Requires permission to run VMs, Rosetta and at least 40 GiB free. Guest allocation: 4 CPUs, 8 GiB RAM, 30 GiB disk. Linux agent accounts are separate from the Mac; no host mounts, engine sockets or signing keys.

```sh
softwareupdate --install-rosetta --agree-to-license
make vm
devshell
```

Wait for `agent: running and ready`. Inside Linux check `whoami` (agent) and the DEVBOX prompt. Then exit back to Mac and qualify before enrolling credentials:

```sh
exit
devqualify
```

Expected: `Guest acceptance passed`. Stop if it fails; use `devstatus` and `devctl logs` on Mac, never run guest commands with sudo. Close existing guest sessions before updating. Check [clipboard isolation](docs/workflow-qualification.md#clipboard-isolation) before autonomous use: reads must be denied and writes must request approval. Basic manual copy is not evidence of that protection. Keep sensitive clipboard contents out of agent sessions until verified.

### GitHub and agent sign-in

Create a [fine-grained GitHub token](https://github.com/settings/personal-access-tokens/new) for selected repositories only, Contents read/write and Pull requests read/write as needed, with an expiry. On Mac, repeat for each resource owner (personal account or approved organization):

```sh
devctl credentials setup OWNER
devctl credentials list
devshell
```

Replace OWNER with the actual owner. Tokens are stored in Mac Keychain and copied via stdin into eight-hour guest caches. All processes sharing the guest agent account can access all enrolled tokens; this is one trust domain. Keep credentials limited. Existing single-token installs may use `devctl credentials migrate OWNER`; `devctl credentials clear` clears guest caches, not the Keychain.

Inside Linux:

```sh
git config --global user.name "Your Name"
git config --global user.email "Your GitHub email"
claude auth login
codex login --device-auth
DEVBOX_GITHUB_OWNER=OWNER gh auth status
```

Enable device-code login in the provider account if required. Follow the browser authentication prompts yourself; do not share codes or tokens. Start `claude` and `codex` separately and send a harmless test prompt; check /model and /status where supported. Claude defaults to opusplan. Codex normal startup must work without --no-daemon. Review cloud GitHub App access separately.

### Renew expired credentials

| Symptom | Recovery |
|---|---|
| Guest GitHub cache expired (8 hours) | Open a new plain cmux tab on Mac and run `devshell`. This refreshes the shared guest caches from Keychain; existing sessions need not stop unless a provisioning update is required. |
| GitHub token expired, revoked or replaced | Create a new scoped PAT on GitHub, run `devctl credentials setup OWNER` on Mac, then `devshell`. This replaces that owner's token and preserves other profiles. |
| GitHub 403 or repository access denied | Check owner selection, repository permissions, organization approval and expiry; refreshing a cache cannot fix missing permissions. |
| Claude login expired | Inside Linux run `claude auth login` and follow the sign-in prompts. |
| Codex login expired | Inside Linux run `codex login --device-auth` and follow the prompts. |

Verify GitHub access inside Linux with `DEVBOX_GITHUB_OWNER=OWNER gh auth status` and `git fetch` in an authorized checkout. Replace OWNER with the actual resource owner. Never paste tokens into an agent prompt, remote URL or shell history. For a suspected compromise, revoke the token at GitHub first; stop affected tasks, clear guest caches with `devctl credentials clear` on Mac, replace the stored token, and re-enter. Clearing caches alone does not revoke tokens or remove them from Keychain, and cannot remove copies already held by running processes.

## 5. Daily development

### Development architecture

```mermaid
flowchart TD
    M["Apple Silicon Mac · human development / cmux"]
    M -->|"devshell (default for autonomous agents)"| L["Isolated Linux VM"]
    M -->|"native tools (on demand)"| N["Native Mac development"]
    M -->|"provider sign-in (optional)"| C["Cloud development"]
    L --> A["Claude Code / Codex · backend, web, infrastructure"]
    A --> T["Rootless containers · Playwright + sandboxed Chrome · tests"]
    N --> X["Xcode / Swift · iOS Simulator · XCTest · Safari"]
    C --> Y["Claude / Codex cloud sessions · remote CI"]
    T --> G["Git repositories and CI"]
    X --> G
    Y --> G
```

| Workload | Execution environment |
|---|---|
| Backend, web, infrastructure, autonomous coding | Isolated Linux guest |
| Native macOS and iOS, Safari, Apple signing and physical devices | Native Mac, human-operated by default |
| Android | Platform-appropriate SDK/emulator, installed when needed |
| Remote tasks and CI | Optional cloud environment |

Use native agents only for explicitly authorized trusted work; see [development modes](docs/development-modes.md) for their weaker isolation. No automatic guest-to-host execution bridge, shared host secrets or universal testing service. The diagram shows choices, not additional mandatory installations.

On Mac, `devshell` starts/reuses the guest. Inside Linux:

```sh
mkdir -p ~/Developer
cd ~/Developer
git clone https://github.com/OWNER/REPO.git
cd REPO
git switch -c feature/task-one
claude
```

Or run `codex`. Herdr is optional inside Linux, not required. Use separate worktrees for concurrent edits. Git selects credentials by repository URL; gh selects by --repo, origin or explicit DEVBOX_GITHUB_OWNER. For task leases/resource limits and disposable caches see [operating guide](docs/operating-guide.md). Ordinary checkouts require their own backups. Use standard agent permissions first.

For project runtimes review mise configuration before trusting it. For web testing on Linux, install project-pinned Playwright dependencies and use system Chrome with sandboxing:

```js
// playwright.config.js — merge into existing project configuration
module.exports = { use: { channel: "chrome", launchOptions: { chromiumSandbox: true } } };
```

No additional browser download is required for that channel. For macOS/iOS/Safari testing use native Mac tools (Xcode/Simulator when needed), not an automatic guest-to-host execution bridge. See [agent workflow](docs/agent-workflow.md).

## 6. Verify the restored setup

- [ ] Mac tools, light terminal, Git identity, private repository fetch and intended profile.
- [ ] Linux `devqualify` passes; repeat after controlled stop/start; Claude and Codex send a successful request; scoped Git fetch and disposable branch push work.
- [ ] Clipboard security checks, editor Lazygit shortcut, project runtime and browser smoke; run project-specific tests when needed.
- [ ] Restore personal files, vaults, unpublished source and required data; verify access; complete a new encrypted backup before retiring the old one.

See [workflow qualification](docs/workflow-qualification.md) for detailed checks and recorded evidence. A green CI run does not replace these operator checks.

## 7. Maintenance and troubleshooting

| Command (Mac) | Purpose |
|---|---|
| `devshell` | Start/update or reuse VM and enter Linux |
| `devstatus` | VM readiness and storage |
| `devctl logs` | Recent provisioning diagnostics |
| `devqualify` | Security and tool smoke checks |
| `devctl stop` | Stop after closing sessions |
| `make health` | Read-only disk and worktree inventory |
| `make guide` | Terminal learning exercises |

After pulling reviewed changes run `make host-config`, reload Zsh and enter `devshell` to apply provisioning changes. Configuration changes currently trigger full provisioning; unchanged ready guests reconnect directly. Do not discard dirty files or delete VM state to fix an installation error. Keep backups and consult [reset and recovery](docs/reset.md).

## References

[Operating guide](docs/operating-guide.md) · [Development modes](docs/development-modes.md) · [Isolation contract](vm/SPEC.md) · [Dotfiles](DOTFILES.md) · [Application choices](docs/applications.md) · [Agent workflow](docs/agent-workflow.md)
