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
make plan PROFILE=personal
make install PROFILE=personal
eval "$(/opt/homebrew/bin/brew shellenv)"
```

### 3. Configure and finish

On a fresh user account, apply the curated shell and macOS settings. On an
existing account, keep personal configuration and resolve any Stow conflicts
before linking. Preview the macOS changes before applying them.

```sh
make stow
bash scripts/install_fzf_git.sh
make macos-plan
make macos
make check-profile PROFILE=personal
```

Zsh configuration is applied only when Zsh is your login shell. The settings
summary lists every applied settings command and the backup location; screenshots default to the clipboard.
`check-profile` checks package installation. [Verify functionality](docs/install.md#functional-verification)
in a new terminal before relying on the setup.

Open Seyal and start developing. [Configure Git identity](docs/install.md#3-git-on-mac)
when you are ready to commit.

## Make it yours

The default is a general developer workstation. For web, backend, mobile,
systems, cloud, DevOps or data work, use a ready-made [developer profile](docs/development-modes.md#selective-development-profiles).
All customization, skipped tools, alternative editors, runtimes, optional
AI and VM setup, and detailed macOS settings are in the [full guide](docs/install.md).
Nothing requires an AI subscription or a VM.

[Contributing](CONTRIBUTING.md)
