# system-setup

**A curated development environment for Apple Silicon Macs.**

Get a productive terminal-first workstation with Seyal, Neovim, Git, Zsh,
fuzzy search, shell shortcuts and sensible macOS settings. No need to choose
every application yourself. Language-specific developer profiles, AI tools
and virtual machines are available when you need them.

[Documentation](https://mahboobmonnamd.github.io/system-setup/) · [Customize your setup](docs/development-modes.md#selective-development-profiles) · [Full setup and recovery guide](docs/install.md)

## Quick start

Use an Apple Silicon Mac with macOS up to date. No reset is required. Back up
existing data and configuration before changing them. For a company Mac, use
the [work profile guide](docs/development-modes.md#general-developer-onboarding)
after obtaining employer approval.

### 1. Prepare

Open Terminal, install Apple's Command Line Tools, and wait for it to finish.

```sh
xcode-select --install
```

### 2. Install

Run each command in order, stopping on errors. Inspect the reviewed revision
and the installation plan before applying it. The default uses the named
trusted [Seyal cask](https://github.com/seyal-org/homebrew-tap/blob/main/Casks/seyal.rb);
Gatekeeper remains enabled.

```sh
mkdir -p ~/Developer
git clone https://github.com/mahboobmonnamd/system-setup.git ~/Developer/system-setup
cd ~/Developer/system-setup
make setup
eval "$(/opt/homebrew/bin/brew shellenv)"
```

### 3. Choose and confirm

`make setup` is interactive and uses plain words and menu numbers, not internal
names. It asks, in order: the machine setup (Personal, Work or Minimal), your
developer profiles (Web, Backend, Mobile and so on), optional individual tools
(choose several), then whether to set up your Git identity and SSH key and
whether to apply the previewed macOS preferences (a separate confirmation). It
ends with one summary and asks before installing anything. What each choice
installs is listed in [What each setup installs](https://mahboobmonnamd.github.io/system-setup/mac-setup/profile-contents/).
Personal includes Seyal, Brave, Bitwarden and the developer foundation; Work
omits them and every AI agent; Minimal is only Git, Stow, jq and ripgrep.
Lima, UTM, Claude Code and Codex are optional tools. Foundation parts and
configuration can be changed under "advanced"; exclude parts in automation with
`SKIP='mise macos'`. Homebrew and GNU Stow are installed automatically.

Nothing is installed until you confirm the summary (`make plan` shows the full plan). Existing files are never
replaced; a conflict stops only that configuration and is reported. macOS
preferences are previewed and applied only with your explicit consent. Git
identity, SSH key and signing setup is offered at the end.

Your choices are saved in `~/.config/system-setup/selection.json` (local and
untracked). Then:

```sh
make verify                 # packages, configuration links and Git identity
make setup ADD='aws mobile' # add profiles, tools or configurations later
make configure              # (re)apply our configuration to tools you already have
make update                 # upgrade only the selected packages, after review
make help                   # every command
```

Use `make plan` to preview without applying and
`make setup YES=1 PROFILE=personal PROFILES="web mobile"` for automation
(macOS preferences need `MACOS_APPLY=1`). Omitted tools are never uninstalled
and no service, VM or agent is started. Zsh configuration applies only when Zsh
is your login shell. [Verify functionality](docs/install.md#functional-verification)
in a new terminal before relying on the setup.

Open Seyal and start developing.

## Make it yours

The default is a general developer workstation. For web, backend, mobile,
systems, cloud, DevOps or data work, use a ready-made [developer profile](docs/development-modes.md#selective-development-profiles).
All customization, skipped tools, alternative editors, runtimes, optional
AI and VM setup, and detailed macOS settings are in the [full guide](docs/install.md).
Nothing requires an AI subscription or a VM.

[Contributing](CONTRIBUTING.md)
