# Managed host and guest entry points. Everything beyond bootstrap is opt-in.

# Dotfile packages linked by `make stow`. ssh and finicky are opt-in:
#   make stow PACKAGES="ssh finicky"
PACKAGES ?= zsh git nvim starship atuin lazygit

# Where `make add` records a package. The default is the untracked local file.
# Override: make add NAME=foo TO=host|shell|dev|vm|utm|work|personal|local
TO ?= local

# Which machine `make check` compares against: work or personal.
PROFILE ?=
# Workload selection is distinct from the personal/work machine policy.
# Empty means "use the remembered selection, then the default" (scripts/profiles.py).
PROFILES ?=
CAPABILITIES ?=
CONFIGS ?=
ADD ?=
SKIP ?=
MACOS_SKIP ?=
DEV_TERMINAL ?=
DEV_EDITOR ?=
WORK_APPROVED ?= 0
export PACKAGES PROFILE PROFILES CAPABILITIES CONFIGS ADD DEV_TERMINAL DEV_EDITOR WORK_APPROVED SKIP MACOS_SKIP YES FRESH MACOS_APPLY

# Legacy install targets have independent Brewfiles. Refuse a skip they
# cannot honor instead of silently installing the excluded tools.
ifneq ($(strip $(SKIP)),)
ifneq ($(filter bootstrap host brew sync shell-tools personal work vm dev utm dotfiles add,$(MAKECMDGOALS)),)
$(error SKIP is supported by plan/install/check-profile and curated Dock only; use the selective installer)
endif
endif

.PHONY: help host brew sync bootstrap shell-tools personal work vm dev dev-check \
	dotfiles stow unstow macos macos-plan touchid guide add check utm \
	obsidian-sync obsidian-sync-install obsidian-sync-uninstall health profiles plan install check-profile \
	setup configure verify update

help:
	@echo "make bootstrap    core host for every mode (CLT, Homebrew, Seyal)"
	@echo "make host         alias for make bootstrap (also: brew, sync)"
	@echo "make agent-sandbox  opt-in: merge the Claude Code sandbox policy into ~/.claude/settings.json"
	@echo "make update       upgrade the selected packages (review first); all of Homebrew without a saved selection"
	@echo ""
	@echo "Setup (docs/install.md)"
	@echo "make setup       interactive: profiles, foundation, tools, configuration; shows the plan, then applies"
	@echo "                 automation: make setup YES=1 PROFILE=personal PROFILES='web mobile' [MACOS_APPLY=1]"
	@echo "                 add later: make setup ADD='aws mobile'   start over: FRESH=1"
	@echo "make plan        read-only resolved plan: packages, configuration, macOS (uses the saved selection)"
	@echo "make install     packages and runtimes only"
	@echo "make configure   link curated configuration for selected or already installed tools"
	@echo "                 CONFIGS=lazygit adds one; SKIP=config:nvim excludes one"
	@echo "make verify      packages, configuration links and Git identity (read-only)"
	@echo "make profiles    list profiles, foundation, tool categories and configurations"
	@echo "                 PROFILE=personal|work PROFILES='web backend' CAPABILITIES='aws containers'"
	@echo "                 SKIP='atuin macos' (omit; nothing is uninstalled; 'none' clears a saved list)"
	@echo "                 DEV_TERMINAL=auto|seyal|existing DEV_EDITOR=auto|neovim|vscode|existing"
	@echo "make check-profile  package inventory only (read-only)"
	@echo ""
	@echo "Development modes (docs/development-modes.md)"
	@echo "make ai-toolkit   inspect guest AI tools (ARGS=status; AI_TOOLKIT_NATIVE=1 for Mac)"
	@echo "make dev          native development tools and default language toolchains"
	@echo "make dev-check    compile/run native Rust, Go, Node and Python smoke tests"
	@echo "make vm           Lima, for the isolated agent guest"
	@echo "make utm          optional desktop OS testing (docs/desktop-vms.md)"
	@echo "Paperclip VM      bash scripts/paperclip-vm.sh create (opt-in; docs/paperclip.md)"
	@echo "Guest VM          scripts/devctl up | status | shell | run | exec | archive | stop | qualify"
	@echo ""
	@echo "Optional host setup"
	@echo "make dotfiles     install shell tools and link dotfiles"
	@echo "make shell-tools  install shell tools and the pinned fzf-git script"
	@echo "make personal     applications for the personal Mac (includes OrbStack)"
	@echo "make work         applications for a company laptop (Colima once approved, no OrbStack)"
	@echo "make add          install + record: make add NAME=ripgrep [TO=shell] [CASK=1]"
	@echo "make check        PROFILE=work|personal: installed but untracked (read-only)"
	@echo "make stow         symlink dotfiles into \$$HOME  (currently: $(PACKAGES))"
	@echo "make unstow       remove those symlinks"
	@echo "make health       read-only disk, worktree, container and VM inventory"
	@echo "make guide        open the terminal muscle-memory HTML guide"
	@echo "make macos-plan   preview curated macOS user preferences (read-only)"
	@echo "make macos        back up and apply selected user preferences — run yourself"
	@echo "                 MACOS_SKIP='dock text' preserves those preference groups"
	@echo "make touchid      enable Touch ID for sudo — run yourself"
	@echo "make obsidian-sync            back up the notes vault now"
	@echo "make obsidian-sync-install    enable hourly vault backup"
	@echo "make obsidian-sync-uninstall  disable hourly vault backup"
	@echo ""
	@echo "Variables: TO=host|shell|dev|vm|utm|work|personal|local  (for make add; default: $(TO))"

profiles:
	@python3 -B scripts/profiles.py profiles

plan install configure setup verify check-profile:
	@python3 -B scripts/profiles.py $@

agent-sandbox:
	python3 scripts/agent_sandbox.py

update:
	@python3 -B scripts/profiles.py update

shell-tools:
	brew bundle --file=brew/Brewfile.shell
	bash scripts/install_fzf_git.sh
	@if [ -f brew/Brewfile.local ]; then brew bundle --file=brew/Brewfile.local; fi

personal:
	brew bundle --file=brew/Brewfile.personal

work:
	brew bundle --file=brew/Brewfile.work

dev:
	brew bundle --file=brew/Brewfile.dev
	bash scripts/native_runtimes.sh install

dev-check:
	bash scripts/native_runtimes.sh check

vm:
	brew bundle --file=brew/Brewfile.vm

utm:
	brew bundle --file=brew/Brewfile.utm

dotfiles: shell-tools stow

# Prepare/link only the selected packages; Zsh requires a Zsh login shell on Mac.
stow:
	bash scripts/stow_dotfiles.sh

unstow:
	stow --dir=stow --target=$(HOME) --delete $(PACKAGES)

check:
	@PROFILE="$(PROFILE)" bash scripts/brew_check.sh

# Install a formula/cask and append it to a Brewfile (default: local) in one
# step, so installed != tracked never happens. CASK=1 forces cask when a name
# exists as both a formula and a cask.
add:
	@test -n "$(NAME)" || { echo "usage: make add NAME=<pkg> [TO=host|shell|dev|vm|utm|work|personal|local] [CASK=1]"; exit 1; }
	@CASK="$(CASK)" bash scripts/brew_add.sh "$(NAME)" "$(TO)"

host brew sync: bootstrap

bootstrap:
	/bin/bash -p scripts/bootstrap.sh

macos-plan:
	bash scripts/macos.sh --plan

macos:
	bash scripts/macos.sh

touchid:
	bash scripts/touchid_sudo.sh

health:
	bash scripts/health.sh

guide:
	open docs/guide/index.html

obsidian-sync:
	bash scripts/obsidian_vault_sync.sh

obsidian-sync-install:
	bash scripts/obsidian_sync_install.sh install

obsidian-sync-uninstall:
	bash scripts/obsidian_sync_install.sh uninstall

# Guest tools are installed during provisioning; activation remains explicit.
.PHONY: ai-toolkit
ai-toolkit:
	@if [ "$$(uname -s)" = Darwin ] && [ "$(AI_TOOLKIT_NATIVE)" != 1 ]; then \
		scripts/devctl exec -- /usr/local/bin/ai-toolkit $(or $(ARGS),status); \
	else bash scripts/ai_toolkit.sh $(or $(ARGS),status); fi
