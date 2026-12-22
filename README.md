# system-setup

**A curated development environment for Apple Silicon Macs.**

[![Checks](https://github.com/mahboobmonnamd/system-setup/actions/workflows/dev-environment.yml/badge.svg)](https://github.com/mahboobmonnamd/system-setup/actions/workflows/dev-environment.yml)
[![Docs](https://github.com/mahboobmonnamd/system-setup/actions/workflows/pages.yml/badge.svg)](https://mahboobmonnamd.github.io/system-setup/)

Get a productive terminal-first workstation with Neovim, Git, Zsh,
fuzzy search, shell shortcuts and sensible macOS settings. No need to choose
every application yourself. Language-specific developer profiles, AI tools
and virtual machines are available when you need them.

[Documentation](https://mahboobmonnamd.github.io/system-setup/) · [What each setup installs](https://mahboobmonnamd.github.io/system-setup/mac-setup/profile-contents/) · [Cheat sheet](https://mahboobmonnamd.github.io/system-setup/tools/cheatsheet/) · [Full setup and recovery guide](docs/install.md)

## What you get

- **One guided command:** `make setup` asks a few questions, shows one plan and installs only after you confirm. Re-run it any time; it changes only what is missing.
- **Homebrew packages** chosen by profile: Web, Backend, Mobile, Systems, Cloud, DevOps, Data, AI video (HyperFrames with video and voice tools; [how to use it with Claude or ChatGPT](docs/ai-video.md)), or just the developer basics.
- **Version-managed languages:** Node, Go, Python, Zig, Flutter and Java through [mise](https://mise.jdx.dev/), Rust through rustup, so each project can pin its own version.
- **Dotfiles with GNU Stow:** Zsh with Starship, fzf, zoxide and Atuin history; Neovim (LazyVim); Git with delta and per-account SSH identities; lazygit. Existing files are never overwritten.
- **macOS defaults:** Finder, keyboard, trackpad, screenshots and a curated Dock, previewed first and backed up before they are applied.
- **Personal and Work modes:** apps and AI agents that need an employer's approval stay off a work Mac unless you approve them.
- **Optional isolation:** run autonomous AI coding agents in a Lima Linux VM instead of your Mac account.

## Quick start

Use an Apple Silicon Mac with macOS up to date. No reset is required. Back up
existing data first. On a company Mac, choose **Work** below; anything that needs
your employer's approval is asked about during setup.

### 1. Prepare

Open Terminal, install Apple's Command Line Tools, and wait for it to finish.

```sh
xcode-select --install
```

### 2. Run the installer

Run these in order. Nothing is installed until you confirm at the end.

```sh
mkdir -p ~/Developer
git clone https://github.com/mahboobmonnamd/system-setup.git ~/Developer/system-setup
cd ~/Developer/system-setup
make setup
```

### 3. Answer a few questions

`make setup` asks in plain words. Move with the arrow keys, press Space to tick or untick and Enter to confirm
(without a terminal that supports it, type menu numbers or names instead):

1. **Machine:** Personal, Work or Minimal.
2. **Profiles:** Web, Backend, Mobile, Cloud, DevOps, Data, AI video and more. Combine as many as you like.
3. **Extra tools:** your profiles are already ticked; add or remove several (for example Lima, VS Code, Java, AWS).
4. **Git identity and SSH key**, and **macOS settings** (previewed first, confirmed separately; applied automatically only on the first setup).

It then shows one summary and asks before installing. What each choice includes is
listed in [What each setup installs](https://mahboobmonnamd.github.io/system-setup/mac-setup/profile-contents/).
Seyal, a terminal app, is an optional tool you can tick on a Personal Mac; Work Macs keep their own terminal.
Existing files are never replaced; a conflict stops only that configuration and
is reported.

Your choices are saved in `~/.config/system-setup/selection.json` (local and
untracked). Then:

```sh
make verify                 # packages, configuration links and Git identity
make setup ADD='aws mobile' # add profiles, tools or configurations later
make configure              # (re)apply our configuration to tools you already have
make update                 # upgrade only the selected packages, after review
make help                   # every command
```

Use `make plan PROFILE=personal` to preview without applying (after the first
`make setup` a bare `make plan` reuses your choices) and
`make setup YES=1 PROFILE=personal PROFILES="web mobile"` for automation
(macOS preferences are applied on the first setup only; `MACOS_APPLY=0` skips, `MACOS_APPLY=1` re-applies; `make macos` always applies). Omitted tools are never uninstalled
and no service, VM or agent is started. Zsh configuration applies only when Zsh
is your login shell. [Verify functionality](docs/install.md#functional-verification)
in a new terminal before relying on the setup.

Open a new terminal window and start developing.

## Make it yours

The default is a general developer workstation. For web, backend, mobile,
systems, cloud, DevOps, data or AI video work, use a ready-made developer profile (see [what each setup installs](https://mahboobmonnamd.github.io/system-setup/mac-setup/profile-contents/)).
All customization, skipped tools, runtimes, optional
AI and VM setup, and detailed macOS settings are in the [full guide](docs/install.md).
Nothing requires an AI subscription or a VM.

## License

[MIT](LICENSE) for this project's own material. Adapted third-party parts keep their licenses; see [third-party notices](THIRD_PARTY_NOTICES.md).

[Contributing](CONTRIBUTING.md)
