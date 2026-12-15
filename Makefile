# Managed host and guest entry points. Everything beyond bootstrap is opt-in.

# Dotfile packages linked by `make stow`. ssh and finicky are opt-in:
#   make stow PACKAGES="ssh finicky"
PACKAGES ?= zsh git nvim starship atuin lazygit ghostty cmux herdr

# Where `make add` records a package. The default is the untracked local file.
# Override: make add NAME=foo TO=host|shell|dev|vm|work|personal|local
TO ?= local

# Which machine `make check` compares against: work or personal.
PROFILE ?=
MONITOR ?= 0

.PHONY: help host brew sync bootstrap host-config shell-tools personal work vm dev dev-check \
	dotfiles stow unstow macos touchid guide add check \
	obsidian-sync obsidian-sync-install obsidian-sync-uninstall health monitor monitor-status

help:
	@echo "make bootstrap    core host for every mode (CLT, Homebrew, cmux, Herdr)"
	@echo "make host         alias for make bootstrap (also: brew, sync)"
	@echo "make host-config  cmux and Herdr settings and agent instructions; required before agent sessions"
	@echo "make agent-sandbox  opt-in: merge the Claude Code sandbox policy into ~/.claude/settings.json"
	@echo "make update       brew update + upgrade, then re-run host-config (review upgrades first)"
	@echo ""
	@echo "Development modes (docs/development-modes.md)"
	@echo "make ai-toolkit   inspect guest AI tools (ARGS=status; AI_TOOLKIT_NATIVE=1 for Mac)"
	@echo "make dev          native development tools and default language toolchains"
	@echo "make dev-check    compile/run native Rust, Go, Node and Python smoke tests"
	@echo "make vm           Lima, for the isolated agent guest (MONITOR=1 includes DevMonitor)"
	@echo "make monitor      install/update DevMonitor for Mac only (no guest changes)"
	@echo "make monitor-status  read provider and VM metrics in this terminal"
	@echo "Guest VM          scripts/devctl up | status | shell | run | exec | archive | stop | qualify"
	@echo ""
	@echo "Optional host setup"
	@echo "make dotfiles     install shell tools and link dotfiles"
	@echo "make shell-tools  only the shell tools in brew/Brewfile.shell"
	@echo "make personal     applications for the personal Mac (includes OrbStack)"
	@echo "make work         applications for a company laptop (Colima once approved, no OrbStack)"
	@echo "make add          install + record: make add NAME=ripgrep [TO=shell] [CASK=1]"
	@echo "make check        PROFILE=work|personal: installed but untracked (read-only)"
	@echo "make stow         symlink dotfiles into \$$HOME  (currently: $(PACKAGES))"
	@echo "make unstow       remove those symlinks"
	@echo "make health       read-only disk, worktree, container and VM inventory"
	@echo "make guide        open the terminal muscle-memory HTML guide"
	@echo "make macos        apply macOS defaults (keyboard/Finder/Dock) — run yourself"
	@echo "make touchid      enable Touch ID for sudo — run yourself"
	@echo "make obsidian-sync            back up the notes vault now"
	@echo "make obsidian-sync-install    enable hourly vault backup"
	@echo "make obsidian-sync-uninstall  disable hourly vault backup"
	@echo ""
	@echo "Variables: TO=host|shell|dev|vm|work|personal|local  (for make add; default: $(TO))"

host-config:
	bash scripts/host_config.sh

agent-sandbox:
	python3 scripts/agent_sandbox.py

update:
	brew update
	brew upgrade
	bash scripts/host_config.sh

shell-tools:
	brew bundle --file=brew/Brewfile.shell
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
ifeq ($(MONITOR),1)
	$(MAKE) monitor
endif

monitor:
	bash desktop/macos/install.sh

monitor-status:
	@python3 -I desktop/macos/status.py

dotfiles: shell-tools stow

# --restow = re-link (safe to run repeatedly; picks up new files)
# --target  = where the symlinks land; --dir = where the packages live
# Pre-creating ~/.ssh (700) stops stow from symlinking the whole directory
# into the repo — only the config file inside it gets linked.
# Touch config.local so `Include ~/.ssh/config.local` always resolves.
stow:
	@mkdir -p $(HOME)/.config $(HOME)/.config/zsh $(HOME)/.ssh && chmod 700 $(HOME)/.ssh
	@touch $(HOME)/.ssh/config.local
	@# Seed machine-local env overrides (gitignored) from the example once
	@if [ ! -f $(HOME)/.config/zsh/env.local.zsh ]; then \
		cp stow/zsh/.config/zsh/env.local.zsh.example $(HOME)/.config/zsh/env.local.zsh; \
	fi
	@# OrbStack (make personal) may write a real ~/.ssh/config
	@# before stow runs. This package owns that path — back up and replace.
	@if [ -n "$(filter ssh,$(PACKAGES))" ] && [ -e $(HOME)/.ssh/config ] && [ ! -L $(HOME)/.ssh/config ]; then \
		bak="$(HOME)/.ssh/config.pre-stow.$$(date +%Y%m%d%H%M%S).bak"; \
		mv $(HOME)/.ssh/config "$$bak"; \
		echo "Moved existing ~/.ssh/config -> $$bak (merge into ~/.ssh/config.local if needed)"; \
	fi
	@# cmux / herdr write real config files on first launch — back up before linking.
	@mkdir -p $(HOME)/.config/cmux $(HOME)/.config/herdr
	@if [ -e $(HOME)/.config/cmux/cmux.json ] && [ ! -L $(HOME)/.config/cmux/cmux.json ]; then \
		bak="$(HOME)/.config/cmux/cmux.json.pre-stow.$$(date +%Y%m%d%H%M%S).bak"; \
		mv $(HOME)/.config/cmux/cmux.json "$$bak"; \
		echo "Moved existing ~/.config/cmux/cmux.json -> $$bak"; \
	fi
	@if [ -e $(HOME)/.config/herdr/config.toml ] && [ ! -L $(HOME)/.config/herdr/config.toml ]; then \
		bak="$(HOME)/.config/herdr/config.toml.pre-stow.$$(date +%Y%m%d%H%M%S).bak"; \
		mv $(HOME)/.config/herdr/config.toml "$$bak"; \
		echo "Moved existing ~/.config/herdr/config.toml -> $$bak"; \
	fi
	stow --dir=stow --target=$(HOME) --restow $(PACKAGES)

unstow:
	stow --dir=stow --target=$(HOME) --delete $(PACKAGES)

check:
	@PROFILE="$(PROFILE)" bash scripts/brew_check.sh

# Install a formula/cask and append it to a Brewfile (default: local) in one
# step, so installed != tracked never happens. CASK=1 forces cask when a name
# exists as both a formula and a cask.
add:
	@test -n "$(NAME)" || { echo "usage: make add NAME=<pkg> [TO=host|shell|dev|vm|work|personal|local] [CASK=1]"; exit 1; }
	@CASK="$(CASK)" bash scripts/brew_add.sh "$(NAME)" "$(TO)"

host brew sync: bootstrap

bootstrap:
	/bin/bash -p scripts/bootstrap.sh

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
