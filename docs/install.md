# Installation and recovery runbook

**A repeatable Apple Silicon Mac development environment, with optional isolated AI coding agents.**

This is the detailed reference for customization, recovery and optional isolated development. New users should start with the [short default setup](../README.md).

[Documentation](https://mahboobmonnamd.github.io/system-setup/) · [Installation checklist](#0-before-erasing-an-existing-mac--mandatory) · [Daily workflow](../site/src/content/docs/getting-started/daily.md) · [Contributing](../CONTRIBUTING.md)

## Choose your setup

| Goal | Existing setup path |
| --- | --- |
| Native development | Developer profiles and selected language toolchains |
| Personal or work Mac | Choose the corresponding application profile; review its contents first |
| AI coding in Linux | Optional Lima guest with explicit qualification and scoped credentials |
| Desktop OS testing | Optional UTM; see [desktop VM testing](desktop-vms.md) |

## Start here

Designed for Apple Silicon macOS. Intel Macs, Linux hosts and Windows hosts are not qualified by this guide. Review [application choices](applications.md) and [development modes](development-modes.md) before installing. You do not need to erase your Mac. Back up existing settings and data before applying changes; on a work Mac obtain employer approval.

After installing Xcode Command Line Tools, clone and inspect the setup:

```sh
git clone https://github.com/mahboobmonnamd/system-setup.git ~/Developer/system-setup
cd ~/Developer/system-setup
make help
```

The commands above assume the parent directory exists; create it with `mkdir -p ~/Developer` if needed. Review the checked-out revision and follow the full checklist below before executing installation targets. Do not run all targets blindly. Homebrew packages track upstream repositories, so this is repeatable provisioning rather than a byte-identical system image.

The default development model is native Mac tools for people, with optional isolated Linux for autonomous agents. Isolation has explicit limits; read the [guest contract](../vm/SPEC.md) and qualify the guest before granting credentials. No agent subscription or VM is required to use the native setup.

## Full installation and recovery checklist

The following runbook preserves the detailed clean-Mac procedure, safety checks and advanced workflows. For an existing Mac, review each step and apply only the changes you need.

## 0. Before erasing an existing Mac — mandatory

**Do not erase until you have verified a real backup and restore.** This repository installs tools and settings, not your files, credentials or databases.

- [ ] Record the reviewed setup commit, personal/work profile and any local-only configuration. Check the setup checkout itself for dirty, ignored and untracked files.
- [ ] Save all host AND guest repositories, unpushed commits, worktrees, stashes and untracked/ignored files. Push what you can; back up the rest. In isolated mode, guest `~/Developer` lives on the VM disk. In shared mode, back up the Mac’s `~/Developer/Developer-vm` directory to a destination outside it (the rest of `~/Developer` is not shared). Managed-task archives cover managed checkouts only.
- [ ] Export databases and container volumes, documents, Obsidian vaults and other application data to an encrypted external backup. Verify an actual restore to another location.
- [ ] Verify access from another device to Apple Account, GitHub, password manager, MFA/recovery codes, Claude and ChatGPT. Keep backup passwords and required signing identities independently recoverable; revoke/reissue lost agent credentials.
- [ ] Follow [reset and recovery](reset.md), including guest export and restore verification. Keep the backup disconnected during installation.

Use only a reviewed, merged revision of this repository. Do not erase relying on an unmerged branch or green CI alone.

## 1. Clean Mac prerequisites

Complete Setup Assistant, install macOS updates, enable FileVault, and sign in to your password manager/account as needed. Open Apple's Terminal or Seyal after the host bundle installs it. Install Command Line Tools:

```sh
xcode-select --install
```

Wait for the installer to finish; verify `xcode-select -p` and `git --version`. Use a native ARM64 terminal, not a Rosetta shell.

On macOS 26+, LockMyKeyboard is an optional tool (`TOOLS=lock-my-keyboard`). Review its unsigned release and follow its explicit cask-trust instructions; do not disable Gatekeeper globally. Work Macs need employer approval for applications and VMs.

## 2. Install Mac tools and settings

**Use `make setup`.** After cloning the repository and installing Apple
Silicon Command Line Tools, run:

```sh
make setup
eval "$(/opt/homebrew/bin/brew shellenv)"
make verify
```

`make setup` is interactive and uses plain words and menu numbers, not internal
names. It asks, in order: the machine setup (Personal, Work or Minimal), your
developer profiles (Web, Backend, Mobile and so on), optional individual tools
(choose several), then whether to set up your Git identity and SSH key and
whether to apply the previewed macOS preferences (a separate confirmation). It
ends with one summary and asks before installing anything. What each choice
installs is listed in [What each setup installs](https://mahboobmonnamd.github.io/system-setup/mac-setup/profile-contents/).
Personal includes Brave, Bitwarden, Google Chrome, Discord, Google Drive,
Claude Code and Codex with the developer foundation (untick any); Work includes none
of the apps or AI agents without your employer's approval; Minimal is only Git, Stow,
jq and ripgrep (`PROFILE=minimal` in automation). Lima, UTM, Seyal and the other
extra tools are optional. Mise and curated Zsh are
always included. Other foundation parts can be changed under "advanced"; exclude
them in automation with `SKIP='macos'`, and one configuration with
`SKIP=config:NAME` (`CONFIGS=installed` links what is already installed). Homebrew and GNU Stow are installed automatically.
`PROFILE=minimal` (or `PROFILES=minimal`) stays small: Git, Stow, jq, ripgrep and the Git
configuration, with no GUI applications or runtimes.

Order of application: Homebrew prerequisites, packages, runtimes, Stow
configuration (Git before the configurations that depend on it), fzf-git, an
offer to set up your Git identity, SSH key and signing, then the macOS
preview. Setup applies the macOS preferences automatically only the first time (a
`preferences-applied` marker is then written under `${XDG_STATE_HOME:-$HOME/.local/state}/system-setup/macos/`);
later runs ask with No as the default and, with `YES=1`, skip them unless `MACOS_APPLY=1`;
`MACOS_APPLY=0` always skips. `make macos` always applies. Existing files are never replaced.
The curated `~/.ssh/config` is opt-in (`CONFIGS=ssh`) or linked by the Git identity step.
A conflict stops that package and the ones that need it and is listed in the summary; identity and macOS steps still run, and setup then exits non-zero. Keep
local Git settings in `~/.gitconfig.local`; it is included last. See the migration section below before resolving a conflict. Zsh
configuration and fzf-git apply only when Zsh is the account's login shell;
nothing changes the login shell.

The selection is remembered in `~/.config/system-setup/selection.json`
(mode 0600, outside the repository). Employer approval is never remembered.
On a Work Mac, interactive `make setup` asks once per run whether your employer has
approved the items that need it; answering no leaves them out. For `make plan` and
automation (`YES=1`), set `WORK_APPROVED=1` for each run that needs it. Variables on the command
line override the remembered values:

| Command | Use |
|---|---|
| `make plan` | Read-only plan: packages, configuration status, macOS preview |
| `make setup` | Interactive; reapplication is safe and idempotent |
| `make setup ADD='aws mobile'` | Add profiles, tools or configurations to the remembered selection. Profiles are presets: `ADD`, `TOOLS` and the interactive menu add tools to them and `SKIP` removes. |
| `make setup YES=1 PROFILE=personal PROFILES="web mobile"` | Non-interactive; macOS preferences are applied on the first setup only (`MACOS_APPLY=0` skips, `=1` forces) |
| `make install` | Packages and runtimes only |
| `make configure CONFIGS=starship` | Configure just that installed tool: no install plan, no unrelated checks; a missing tool is an error, never an install. `CONFIGS=installed` covers every installed tool; `SKIP=config:nvim` excludes one |
| `make configure` | Apply the configuration the remembered selection resolves to |
| `make verify` | Packages, configuration links and the effective Git identity, signing and SSH key selection (read-only). Exit 0 verified, 1 failed, 2 incomplete because Git identity is not set up |
| `make update` | Upgrade only selected, installed packages after listing them. Any explicit or remembered selection stays scoped to it; only with no selection at all does it keep the old whole-Homebrew upgrade |
| `FRESH=1`, `SKIP=none` | Ignore the remembered selection, or clear a remembered list |

`TOOLS=lazygit` adds just that package, without the rest of its bundle (a work-policy bundle keeps its approval requirement). `PROFILES=minimal` never silently inherits a remembered selection's tools, exclusions or configurations: use `FRESH=1`, or clear them with `TOOLS=none SKIP=none CONFIGS=none`. `DEV_TERMINAL`, `DEV_EDITOR` and `CAPABILITIES` were removed and fail with guidance (`SKIP=seyal`, `SKIP=neovim`, `TOOLS`).

Omitted tools are never uninstalled, and no service, VM or agent is started.
If setup is interrupted, rerun `make setup`; the selection was saved before
anything was applied and every step is repeatable. AI, containers and
virtualization remain opt-in; Xcode and account/SDK onboarding are manual. `make bootstrap` installs only the prerequisites (Command Line Tools and the pinned Homebrew); `make setup` runs it for you. `profiles.json` is the single catalogue for every package, and the old Brewfile bundles (`make dev`, `make personal`, `make work`, `make dotfiles`, `make vm`, `make utm`, `make add`, `make check`) were removed. Use `TOOLS=...` instead (for example `TOOLS=lima`).
See [selective profiles and examples](development-modes.md#selective-development-profiles).

The Seyal cask is installed with an explicit trust of that one cask from the project's tap, not the entire tap. Review the [cask source](https://github.com/seyal-org/homebrew-tap/blob/main/Casks/seyal.rb) before installing. It does not disable system Gatekeeper.

The setup checkout supplies Mac shell and application settings. Keep the trusted checkout outside `~/Developer/Developer-vm` if using shared Lima; `~/Developer/system-setup` is outside that share. The shell uses its linked checkout, so do not move it without relinking. Set `SYSTEM_SETUP` if you keep a separate trusted controller checkout.

Use native Mac tools for human-operated development. If you run an agent directly on the Mac, [apply its host sandbox settings explicitly](development-modes.md#sandboxed-host-agents). Installing the shared agent roles does not enable those settings.

### Functional verification

`make check-profile` (or `make verify`) confirms selected Homebrew package installation only.
Repeat the same profiles, tools, skips and policy used during install.
In a new Seyal/Terminal window (or your chosen terminal), confirm the expected
shell, prompt, directory navigation, Git and fuzzy search. If using Zsh:

```sh
zsh -ic 'git --version && fzf --version && alias gco'
```

Try Tab completion, a Git alias reminder and an fzf-git shortcut in a test
repository. If using Neovim, run `nvim --headless -u NONE -i NONE '+quit'`
to check the binary, then open Neovim normally and verify the reviewed
LazyVim configuration and editor workflow separately (plugin bootstrap may
download dependencies). Type into Seyal and check resize, input and paste.

Check only the runtimes installed by your profiles. Run the commands below
from a trusted neutral directory, or use a reviewed project's pinned versions:

```sh
mise exec -- node -e 'console.log("node-ok")'
mise exec -- python -c 'print("python-ok")'
mise exec -- go version
rustc --version
cargo --version
```

`make dev-check` runs compile/run
smoke tests for Rust and the mise runtimes you selected. It is not the selective
profile inventory check. Finish by building and testing your actual project;
mobile SDKs, VM isolation and GUI behavior require separate qualification.

### Optional desktop OS testing

Select UTM (`TOOLS=utm`) only when a graphical OS test is needed. See [desktop VM testing](desktop-vms.md) for Ubuntu and Windows ARM64 profiles, accelerated graphics checks and safe test snapshots. This does not replace OrbStack or Lima.

### Optional AI development toolkit

See [AI toolkit](ai-toolkit.md) for the guest’s pinned Serena installation, optional documentation and memory MCP servers, and explicit project activation. No custom skills or background services are installed.

### Curated macOS preferences

Preview, then explicitly apply preferences as the intended logged-in user.
Application installation never runs this step automatically.

```sh
make macos-plan
make macos
```

The developer policy retains the repository's original opinionated
workstation preferences. It is **not** a reset to Apple's factory defaults.

| Curated developer setting | Default |
|---|---|
| Appearance | Light, no automatic switching, reduced desktop tinting |
| Keyboard | Fast repeat (disables press-and-hold accents), full keyboard navigation |
| Text input | Disable smart quotes/dashes, auto-capitalize, spelling correction and double-space period |
| Trackpad | Tap to click, three-finger drag |
| Finder | Extensions and warning, path/status bars, list/folders first, current-folder search, new windows in ~/Developer, mounted drives and servers visible |
| External/network storage | No .DS_Store writes on USB/network stores |
| Dock | Size 56, bottom, always visible, fast auto-hide timing, translucent hidden apps, no magnification, minimize into app, no recents, stable Spaces, process indicators; preserve pins and hot corners |
| Screenshots | Clipboard, ~/Screenshots file fallback, no window shadow |
| Save dialogs | Expanded dialogs, prefer local documents rather than defaulting to iCloud |
| Window animations | Original legacy fast resize value, animations enabled (best effort) |
| Activity Monitor/printing | Open window, CPU Dock icon, all processes sorted by CPU; quit printer queue when finished |
| Battery | Legacy percentage preference; verify/enable the visible modern Menu Bar setting manually |

Apple describes the user-facing [Finder extension settings](https://support.apple.com/guide/mac-help/mchlp2304/mac),
[text substitutions](https://support.apple.com/guide/mac-help/mh35735/mac) and
[Desktop & Dock settings](https://support.apple.com/guide/mac-help/mchlp1119/mac).
Underlying preference keys are implementation details, not stable Apple APIs;
verify the actual UI after applying. The script does not claim to enforce them
on managed machines.

The setup preview lists proposed commands. The terminal prints every successful
actual preference write/deletion and directory action after apply, plus effective
settings, preserved groups and the backup location. On failure it reports
partial progress. Reapplying a value may not change an existing preference.
`make macos` and `make macos-plan` use the saved selection (machine, profiles, `MACOS_SKIP`); variables given on the command line override it. Users do not need to choose options to get this curated setup. Repeat identical
options with plan and apply if customization is needed:

| Option | Effect |
|---|---|
| `MACOS_SETTINGS=basic` | File extensions/warnings and Finder path/status only, other preferences preserved unless explicitly selected |
| `MACOS_SKIP="appearance dock"` | Preserve selected groups, overriding all defaults and explicit flags |
| `KEY_REPEAT=preserve` | Keep existing key repeat and accent entry (fast is the developer default) |
| `TRACKPAD_GESTURES=0` | Preserve existing gestures (tap and three-finger drag are the developer default) |
| `CURATED_DOCK=0` | Keep your existing pinned apps. In developer mode the curated Dock is applied on the first apply only (later runs keep your pins; `CURATED_DOCK=1` re-applies) and never by default with `PROFILE=work`: installed Apps/Launchpad, Safari, selected terminal and applicable selected GUI editor/mobile SDK apps |
| `DOCK_SIZE=48 DOCK_POSITION=left DOCK_AUTOHIDE=true` | Override the original geometry; each also accepts `preserve` |
| `HOT_CORNERS=1` | Shift + bottom-right shows Desktop; other corners unchanged |
| `SCREENSHOT_TARGET=file`, `clipboard` or `preserve` | Developer defaults to clipboard; basic defaults to preserve (no screenshot writes) |
| `SCREENSHOT_FOLDER=preserve` | Keep the existing file destination rather than the developer's ~/Screenshots fallback |
| `SCREENSHOT_SHADOW=show` or `preserve` | Override the no-window-shadow developer default |
| `RELOAD_UI=0` | Default reloads only affected Finder/Dock after changes; set 0 to log out/in later instead |

Valid skip groups: `appearance finder text keyboard dock trackpad screenshots saving animations apps battery`.
Use `MACOS_SKIP` to keep a personal group or override it manually in System
Settings afterwards. Skips take precedence over explicit options.

For example, `make macos-plan PROFILES=mobile SKIP=neovim TOOLS=vscode CURATED_DOCK=1`
previews the mobile-oriented Dock with the selected installed editor and SDK app.
For screenshots, `make macos-plan SCREENSHOT_TARGET=file` previews saving to
`~/Screenshots`; `SCREENSHOT_FOLDER=preserve` retains an existing file location
even with clipboard mode. `SCREENSHOT_TARGET=preserve` or `MACOS_SKIP=screenshots`
leaves all screenshot preferences unchanged. This is our developer default, not Apple's factory
default. Verify in Cmd+Shift+5 → Options → Clipboard; take a non-sensitive
screenshot and paste it. If the setting is not respected on your macOS version,
choose Clipboard in Screenshot Options manually, or hold Control with the
screenshot shortcut (see [Apple's screenshot guide](https://support.apple.com/guide/mac-help/mh26782/mac)).
The optional Dock uses the same profile resolver and honors `SKIP`; repeat
your package selection when previewing it. It only pins installed known
applications (Apple Terminal is the fallback for an existing terminal choice;
manually pin another preferred terminal). Default Dock pins remain untouched.

Before writes, the script exports affected preference domains into a private
directory under `${XDG_STATE_HOME:-$HOME/.local/state}/system-setup/macos` and records
domains that did not exist. Backups must be valid property lists; a failed
backup prevents preference writes. Only domains affected by the selected
settings are backed up; if all groups are skipped, no settings backup or
preference writes are needed. Retain
this local backup (do not commit or share it); to recover, prefer changing only
the affected settings in System Settings, or inspect and explicitly run
`defaults import DOMAIN PATH_TO_BACKUP_PLIST` for a saved domain. Importing an
entire domain can overwrite preferences changed since backup. Also, importing
a backup alone can retain keys that were absent before setup. Compare the
affected keys from the original preview against the saved plist (inspect with
`plutil -p PATH_TO_BACKUP_PLIST`) and the current `defaults read DOMAIN`.
For a key confirmed absent in the backup and introduced by setup, explicitly
run `defaults delete DOMAIN KEY` to restore the original absence. For a
previously absent domain (recorded in `absent-domains.txt`), review and remove
only the specific newly created keys, not the entire domain. Verify the
restored values and UI. Do not delete unrelated preferences or overwrite a
newer personal change without review.
An interrupted apply may be partial. Close System Settings manually before apply.
The original ~/Developer and ~/Screenshots directories are created only for
selected settings; recovery does not delete directories or their contents.
No application removal, privilege grants, forced UI restart, power policy or
personal account/security changes occur by default. The original Library
visibility filesystem flag and host-specific (ByHost) battery/Photos toggles
remain manual: ordinary user preference backups do not qualify their recovery.
`make touchid` remains a separate optional privileged action.

### Manual macOS checklist

- [ ] Appearance: developer defaults to Light; use the appearance skip or System Settings to choose dark/auto and display/accessibility text size.
- [ ] Network → [Firewall](https://support.apple.com/guide/mac-help/mh11783/mac): enable as approved; review incoming exceptions.
- [ ] Privacy & Security: [FileVault](https://support.apple.com/guide/mac-help/mh11785/mac) on with recovery access; keep Gatekeeper/SIP intact and review Full Disk Access, Accessibility, Screen Recording and Automation. Grant only specific needs.
- [ ] Lock Screen: require password immediately after sleep/screensaver; choose a practical idle timeout.
- [ ] General → [Software Update](https://support.apple.com/guide/mac-help/mchla7037245/mac): enable automatic security/system data updates.
- [ ] General → Sharing: turn off unused Remote Login, Screen Sharing, Remote Management and file sharing; retain explicitly needed access.
- [ ] General → [Login Items & Extensions](https://support.apple.com/guide/mac-help/mtusr003/mac): review and keep only needed background items.
- [ ] Spotlight clipboard history: optional and potentially exposes copied secrets; review retention, clear accidental secret copies, and follow employer policy.
- [ ] Battery: choose charging behavior appropriate to the hardware and usage, using supported System Settings options.
- [ ] Desktop & Dock: verify pinned apps, native tiling and selected hot corners.
- [ ] Menu Bar / Control Center: enable/verify battery percentage, Wi-Fi and essential items (modern battery toggle is manual).
- [ ] Finder: show ~/Library manually if wanted (old setting, not covered by plist backups).
- [ ] Image Capture: choose not to auto-open Photos for connected devices if wanted; current-host settings are manual.
- [ ] Cmd+Shift+5 → Options: verify screenshot destination (Clipboard or selected folder).
- [ ] Finder: add Developer, Documents, Downloads and (if used) Screenshots to Favorites.
- [ ] Focus / Notifications: configure Development, Meetings and Personal as desired; retain urgent contacts and calendar reminders.
- [ ] Spotlight search privacy: exclude only known disposable caches if necessary, not the entire home or Developer directory.
- [ ] Browser: separate personal and development profiles; do not store agent credentials in personal browser profiles.

### First launch checklist

Only check applications actually selected; the Personal setup installs Brave, Bitwarden, Google Chrome, Discord, Google Drive, Claude Code and Codex, and the rest below, including Seyal, are optional tools.

- [ ] Seyal: open from Applications and verify the local terminal starts. Use `devctl shell` to enter Lima; Herdr is installed in the Linux guest.
- [ ] OrbStack (container engine tool, personal): complete initial setup and verify Docker access.
- [ ] Loop (optional tool): grant Accessibility manually; configure radial trigger and window shortcuts without conflicts.
- [ ] Bitwarden and Brave (personal): sign in, restore required profile/extensions and configure autofill as desired.
- [ ] Obsidian (optional tool): open or selectively restore your vault.
- [ ] LockMyKeyboard (where installed): verify launch and intended keyboard-lock behavior.
- [ ] Neovim: open once, allow reviewed plugin setup to finish, and verify editing and Space-g-g.

Restore documents selectively rather than migrating old system settings wholesale. Xcode and Android Studio are needed only by relevant mobile workloads; host coding agents and additional clipboard managers remain optional.


```sh
brew --version
mise --version
git --version
nvim --version | head -n 1
make verify
```

`make verify` is a read-only inventory, not a security qualification. A language profile installs native Rust/Cargo/Clippy/Rustfmt through Rustup and Node 24, Go (stable), Python 3.13, Zig (latest), Flutter (latest) and Java (Temurin 25 LTS) defaults through mise if not already configured. It preserves existing defaults. Open a new Zsh shell and run `make dev-check` to compile/run native smoke programs. Inside a reviewed project use `mise install` for its pinned runtimes; Rustup honors `rust-toolchain.toml`. Do not configure a global mise Rust version unless deliberately coordinating it with Rustup version files. The setup does not provision Linux; install project runtimes separately there.

## 3. Git on Mac

```sh
./scripts/git_setup.sh personal
```

`make setup` offers this step. Normal setup is local-only: it verifies and reuses an existing complete profile without prompting or changing files. If repair is needed, it reuses saved name/email and the existing SSH key pair; only missing identity values are requested. A new key is generated only when neither key file exists; choose a passphrase. Incomplete or symlinked key pairs are refused, never overwritten. To intentionally change an identity, use `bash scripts/git_setup.sh --edit personal` (or `work`).

GitHub registration is separate and optional: `bash scripts/git_setup.sh --register personal` (or `work`). If GitHub CLI is signed in, it checks authentication and signing registration on the named account and skips already registered keys. Uploading missing or unverified keys, copying the public key, and opening the browser each require explicit consent (default no). If registration is incomplete, review https://github.com/settings/keys yourself. Never upload the private key. Verify live access with `ssh -T git@github.com` (work: `ssh -T git@github.com-work`); local verification alone does not prove remote registration.

The script links Git and SSH via GNU Stow (included in the minimal profile). Existing conflicting configurations are kept and setup returns nonzero. If you keep your own SSH config, review the printed host block and explicitly run `GIT_SETUP_CONFIGS=git bash scripts/git_setup.sh personal` (or `work`). Use `SKIP=config:ssh` in the setup selection if you intentionally manage SSH yourself. The work alias must still resolve. If an existing `~/.gitconfig` blocks linking, review and merge it into `~/.gitconfig.local` as described below. Local identity verification: `./scripts/git_setup.sh --check` (also part of `make verify`). For work use the work profile and its SSH host alias instead. Switch this checkout to the appropriate SSH remote (personal example):

```sh
git remote set-url origin git@github.com:mahboobmonnamd/system-setup.git
git whoami
git fetch origin
gh auth login --git-protocol ssh
```

### Migrating existing configurations

Stow owns only the selected curated links. It never adopts, overwrites, or
automatically merges unknown files or links from another checkout. A conflict
is an incomplete operation, not a successful setup. To migrate, review the
diff against the corresponding file under `stow/` and make a private backup
outside the checkout before moving any conflicting file. Never use
`stow --adopt` on a private configuration or key.

| Existing file | Supported local customization |
| --- | --- |
| `~/.ssh/config` | Review and merge existing hosts/includes into `~/.ssh/config.local`, or explicitly keep your own SSH configuration. Keep keys and known_hosts in place. |
| `~/.gitconfig` | Merge local settings into `~/.gitconfig.local`; review identity, signing and includes for precedence. |
| `~/.zshrc` | Move only reviewed custom statements into `~/.config/zsh/env.local.zsh`. Alternatively keep your own shell and exclude `config:zsh`. |
| `~/.config/starship.toml` | Keep a separate user-owned TOML and set `STARSHIP_CONFIG` in the local Zsh override, or exclude `config:starship`. |

If older Stow installations folded the entire `~/.config/git` directory into
the checkout, do not restow until you have reviewed that link and copied
local identity files and allowed_signers to a private backup. Remove only the
directory symlink, create a real local directory, restore the private files
there (not the curated files). After verifying the backup and local copies,
move old generated identity and allowed_signers files out of the Stow source
into the private backup, then link the Git package. Stow ignores these
generated file names even if present in a checkout; never commit them.

Do not blindly concatenate SSH configurations: `Host` / `Match` scope and first
value precedence matter. Check each existing alias with `ssh -G alias`
before and after the migration; test live connectivity separately. Retain
backups until validation is complete. For normal migrations, move only the
reviewed original file aside (never a private key), then run
`make stow PACKAGES=ssh` or the corresponding package. Restore the
original if linking fails. Re-run `make configure` only for the selected packages.

Git commit identity is chosen by the SSH remote (both scp-style and
`ssh://git@...` URLs). HTTPS, other hosts and repositories with no remote
do not automatically select a personal or work identity; set an explicit
repository-local `git config user.name` and `git config user.email` when
appropriate, and review signing settings. `git whoami` now reports a missing
identity as an error rather than printing empty brackets. A successful
`ssh -T` proves authentication, not Git commit identity or signing.

Host gh login is optional for CLI PR work. Check identity in each repository before committing. See [Git guide](https://mahboobmonnamd.github.io/system-setup/tools/git/).

## 4. Lima for Linux agents (optional)

Requires permission to run VMs and Rosetta. New guest sizes are chosen from the Mac’s CPU, RAM, and available storage. A 24 GiB Mac with a 1 TB SSD defaults to 12 GiB RAM and a 200 GiB disk when sufficient space is free. Run `./scripts/devctl sizing` first. Existing guests keep their size until explicitly resized while stopped. Linux agent accounts are separate from the Mac. Isolated mode keeps Mac projects, engine sockets and signing keys outside the VM. Shared mode gives the guest read/write access to the Mac’s `~/Developer/Developer-vm` directory only.

```sh
softwareupdate --install-rosetta --agree-to-license
make setup ADD=lima
devctl up --isolated  # choose --shared instead to mount ~/Developer/Developer-vm read/write
devshell
```

Use `top`, `podman stats` and `df -h` in Linux for processes, containers and disk use; `btop` covers the Mac.

Wait for `agent: running and ready`. Inside Linux check `whoami` (agent) and the DEVBOX prompt. Then exit back to Mac and qualify before enrolling credentials:

```sh
exit
devqualify
```

Expected: `Guest acceptance passed`. Stop if it fails; use `devstatus` and `devctl logs` on Mac, never run guest commands with sudo. Close existing guest sessions before updating. Check [clipboard isolation](workflow-qualification.md#clipboard-isolation) before autonomous use: reads must be denied and writes must request approval. Basic manual copy is not evidence of that protection. Keep sensitive clipboard contents out of agent sessions until verified.

### GitHub and agent sign-in

Create a [fine-grained GitHub token](https://github.com/settings/personal-access-tokens/new) for selected repositories only, Contents read/write and Pull requests read/write as needed, with an expiry. On Mac, repeat for each resource owner (personal account or approved organization):

```sh
devctl credentials setup OWNER
devctl credentials list
devshell
```

Replace OWNER with the actual owner. Tokens are stored in Mac Keychain and copied via stdin into seven-day, memory-only guest caches. Normal Mac reconnects and managed runs refresh them. The cache lifetime is independent of GitHub PAT expiry; it is lost on VM restart or cache-daemon exit. All processes sharing the guest agent account can access all enrolled tokens; this is one trust domain. Keep credentials limited. Existing single-token installs may use `devctl credentials migrate OWNER`; `devctl credentials clear` clears guest caches, not the Keychain.

Inside Linux:

```sh
git config --global user.name "Your Name"
git config --global user.email "Your GitHub email"
claude auth login
codex login --device-auth
DEVBOX_GITHUB_OWNER=OWNER gh auth status
```

Enable device-code login in the provider account if required. Follow the browser authentication prompts yourself; do not share codes or tokens. Start `claude` and `codex` separately and send a harmless test prompt; check /model and /status where supported. Claude defaults to opusplan. Codex normal startup must work without --no-daemon. Review cloud GitHub App access separately.

### Remote control from your phone

On a Personal Mac, confirmed `make setup` seeds missing Remote Control preferences
for the selected Claude Code and Codex packages. Close active agent sessions and stop any running Codex daemon before
running setup. The user setting `remoteControlAtStartup` in Claude's `settings.json`
and daemon setting `remoteControlEnabled` in Codex's `app-server-daemon/settings.json`
default to true only when absent (honoring `CLAUDE_CONFIG_DIR` and `CODEX_HOME`).
Explicit opt-outs and all other JSON settings are preserved; linked, invalid or
extra-protected settings files are left untouched and reported. Work profiles, package-only
`make install`, configuration-only `make configure` and guest provisioning are
unchanged. No sandbox, network, account or project policy is changed. Setup
does not launch or restart agents or daemons, sign in or pair devices.

For an existing Personal Mac, rerun the confirmed `make setup` with your
remembered selection with agents and the Codex daemon stopped. A running Codex
daemon does not adopt the seeded preference until restart. Start Claude normally after login;
use its `/config` Remote Control option to turn auto-connect off or on. For Codex,
use the commands below when needed, with no active daemon work: starting remote
control explicitly overrides a saved disabled preference. To opt out, use the
disable command below. Verify eligibility and actual phone access after login;
the preferences alone do not prove connectivity.

Guest Claude Code defaults to Remote Control at interactive session startup, subject to account and project policy. Open the Claude mobile app with the same account and select the connected session. Use `/remote-control` inside Claude if it is not connected.

Guest Codex 0.174.0 defaults to remote control enabled in its managed daemon settings (`~/.codex/app-server-daemon/settings.json`). Existing explicit preferences are preserved. Provisioning does not start or restart the daemon or pair a phone. After ChatGPT login and with no active Codex work to interrupt, run:

```sh
codex remote-control start
codex remote-control pair
```

Pair only if needed, using the same account in the ChatGPT mobile app. Subsequent eligible plain Codex sessions use the shared daemon and its saved preference. To turn off Codex remote control, run `codex app-server daemon disable-remote-control` when no work is active; this can restart the server. Claude can be disabled for a project through its local settings. No inbound ports are opened. The host or VM must remain running and online, and remote sessions follow provider availability and account policy. A paired device can steer the guest agent, so keep account and device access secure. Monitor VM-wide resources: daemon-owned work is not tied to any one checkout.

[Codex 0.174.0 daemon lifecycle](https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/app-server-daemon/README.md) · [Claude Remote Control](https://code.claude.com/docs/en/remote-control).

### Codex first-login notice

On Codex 0.174.0, `Running without the shared background server: GCP sign-in requires embedded mode` can appear during initial onboarding when no authentication is saved and the provider setup wizard is enabled. It is not a daemon failure or a requirement to use Google Cloud. Complete ChatGPT sign-in with `codex login --device-auth`, check `codex login status`, then launch plain `codex` and check `/status`. Do not disable the daemon merely to suppress this notice. If normal startup still fails after login, record the exact error and version. [Version-specific startup implementation](https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/tui/src/startup_orchestration.rs).

### Renew expired credentials

From a separate Mac terminal, refresh all enrolled owner caches without opening a guest shell, restarting agents or provisioning:

```sh
devctl credentials refresh                 # default: 7 days
devctl credentials refresh --cache-hours 24 # optional: 1–720 hours for this refresh only
```

The next normal reconnect or managed run uses the seven-day default again. GitHub expiration and revocation still apply. The guest must be running and pass the usual security admission checks.

| Symptom | Recovery |
|---|---|
| Guest GitHub cache expired (7 days by default), or VM restarted | Run `devctl credentials refresh` from a separate Mac terminal. Existing agents need not stop; no provisioning occurs. |
| GitHub token expired, revoked or replaced | Create a new scoped PAT on GitHub, run `devctl credentials setup OWNER` on Mac, then `devctl credentials refresh`. This replaces that owner's token and preserves other profiles. |
| GitHub 403 or repository access denied | Check owner selection, repository permissions, organization approval and expiry; refreshing a cache cannot fix missing permissions. |
| Claude login expired | Inside Linux run `claude auth login` and follow the sign-in prompts. |
| Codex login expired | Inside Linux run `codex login --device-auth` and follow the prompts. |

Verify GitHub access inside Linux with `DEVBOX_GITHUB_OWNER=OWNER gh auth status` and `git fetch` in an authorized checkout. Replace OWNER with the actual resource owner. Never paste tokens into an agent prompt, remote URL or shell history. For a suspected compromise, revoke the token at GitHub first; stop affected tasks, clear guest caches with `devctl credentials clear` on Mac, replace the stored token, and re-enter. Clearing caches alone does not revoke tokens or remove them from Keychain, and cannot remove copies already held by running processes.

## 5. Daily development

### Development architecture

```mermaid
flowchart TD
    M["Apple Silicon Mac · human development / Seyal"]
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

Use native agents only for explicitly authorized trusted work; see [development modes](development-modes.md) for their weaker isolation. No automatic guest-to-host execution bridge, shared host secrets or universal testing service. The diagram shows choices, not additional mandatory installations.

On Mac, `devshell` starts/reuses the guest. Inside Linux:

```sh
mkdir -p ~/Developer
cd ~/Developer
git clone https://github.com/OWNER/REPO.git
cd REPO
git switch -c feature/task-one
claude
```

Or run `codex`. Herdr is provisioned in the Linux guest for persistent agent sessions; you can also run agents directly in the guest shell. Use separate worktrees for concurrent edits. Git selects credentials by repository URL; gh selects by --repo, origin or explicit DEVBOX_GITHUB_OWNER. Clone with plain Git (`git clone URL ~/Developer/my-project`), `cd` into it and run `claude` or `codex`. For parallel tasks add `/worktrees/` to `.git/info/exclude`, then use `git worktree add worktrees/TASK -b TASK`. Ordinary checkouts require their own backups: push branches, or copy files out with `devctl pull-file` and `devctl pull-dir`. See [clones and worktrees](../site/src/content/docs/ai-agents/workspaces.md). Use standard agent permissions first.

For project runtimes review mise configuration before trusting it. For web testing on Linux, install project-pinned Playwright dependencies and use system Chrome with sandboxing:

```js
// playwright.config.js — merge into existing project configuration
module.exports = { use: { channel: "chrome", launchOptions: { chromiumSandbox: true } } };
```

No additional browser download is required for that channel. For macOS/iOS/Safari testing use native Mac tools (Xcode/Simulator when needed), not an automatic guest-to-host execution bridge. See [agent workflow](agent-workflow.md).

### Import a Mac screenshot into Linux

`devctl paste-image` explicitly imports the current Mac clipboard image into the running, admitted Lima guest and prints its guest path. Paste or attach that path in the guest agent. For explicit PNG bytes from another source, use `devctl paste-image --stdin-png`. This is a one-time manual import; there is no terminal-specific image paste relay or automatic clipboard sync.

Only an explicitly requested PNG (up to 20 MiB) is written to the guest's private temporary image directory outside repositories. All processes using the guest agent account can read imported images. Remove sensitive images when finished; stale-image cleanup is best effort.

## 6. Verify the restored setup

- [ ] Mac tools, light terminal, Git identity, private repository fetch and intended profile.
- [ ] Linux `devqualify` passes; repeat after controlled stop/start; Claude and Codex send a successful request; scoped Git fetch and disposable branch push work.
- [ ] Guest image import, editor Lazygit shortcut, project runtime and browser smoke; run project-specific tests when needed.
- [ ] Restore personal files, vaults, unpublished source and required data; verify access; complete a new encrypted backup before retiring the old one.

See [workflow qualification](workflow-qualification.md) and [disposable VM reliability validation](development-reliability.md) for detailed checks and recorded evidence. A green CI run does not replace these operator checks.

## Experimental shared workspace (new guest only)

After disposable qualification and review, `devctl up --shared` mounts the Mac’s `~/Developer/Developer-vm` read/write and exposes it as `~/Developer` in Linux. Keep the trusted setup checkout and linked Mac configuration outside `~/Developer/Developer-vm`; do not move a linked checkout without relinking. Choose isolated mode for untrusted agents or sensitive projects. See [shared workspace mode](shared-workspaces.md) for backup and recreation.

## Copy files from Linux to the Mac

From a Mac terminal, use `devctl pull-file /home/agent/Developer/project/report.pdf ~/Developer/report.pdf` for one generated file, or `devctl pull-dir /home/agent/Developer/project ~/Developer/project.tgz` for an idle directory. Destinations must not exist. These commands never start or provision the guest, never push to Git, and never unpack an archive on the host. Push branches with Git for anything else, including linked worktrees. See [shared workspace proposal](shared-workspaces.md).

## 7. Maintenance and troubleshooting

| Command (Mac) | Purpose |
|---|---|
| `devshell` | Enter Linux; reuse an admitted running guest or start a stopped one |
| `devstatus` | VM readiness and storage |
| `devctl logs` | Recent provisioning diagnostics |
| `devqualify` | Security and tool smoke checks |
| `devctl stop` | Stop after closing sessions |
| `make health` | Read-only disk and worktree inventory |
| `make guide` | Terminal learning exercises |
| `make cheatsheet` | One-page shortcut sheet in the terminal (printable on the site) |

After pulling reviewed changes, update only what changed and reload Zsh. For a running guest, `devshell` can reconnect with compatible updates still pending; `devctl reconnect` never starts or provisions a guest. Use `devctl status` and `devctl recover` to inspect blocking workloads even when reconnection is refused, and apply guest changes explicitly with `devctl up` during idle maintenance. See [what devctl recover does and why](maintenance-recovery.md).

### Zsh reports insecure completion directories

If a new Zsh session reports `compinit: insecure directories`, run
`compaudit` from Zsh instead of ignoring the warning. For example, on an
Apple Silicon Mac, a group-writable Homebrew share directory can be reported
as insecure:

```sh
compaudit
ls -lde /opt/homebrew/share
```

If the reported directory is exactly `/opt/homebrew/share`, is a real
directory owned by your account, and is writable by the group or others
unintentionally, remove only those write permissions:

```sh
chmod go-w /opt/homebrew/share
compaudit
```

No output from `compaudit` means the current completion audit found no
insecure directories. Open a new Zsh session to confirm the warning is gone.
On other installations, inspect the actual path reported by `compaudit`
(e.g. an Intel Mac may use a different Homebrew prefix). If ownership,
ACLs, a symlink, or intentional shared access is involved, review with
the administrator before changing permissions. Do not recursively chmod
Homebrew, change ownership indiscriminately, or disable completion security
checks. Recheck after Homebrew changes if the warning returns. This is a
manual diagnosis; system-setup does not change Homebrew permissions on
shell startup.

## References

[Operating guide](operating-guide.md) · [Development modes](development-modes.md) · [Isolation contract](../vm/SPEC.md) · [Dotfiles](../DOTFILES.md) · [Application choices](applications.md) · [Agent workflow](agent-workflow.md) · [Optional MCP tools](mcp.md)
