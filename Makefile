# Workstation entry points: `make help`; the optional guest and AI tools: `make help-guest`.

# Dotfile packages linked by `make stow`. ssh (a curated ~/.ssh/config) and finicky are opt-in:
#   make stow PACKAGES="ssh finicky"   or   make configure CONFIGS=ssh
# Git identity setup (scripts/git_setup.sh) links ssh itself once it has created the matching key.
PACKAGES ?= zsh git nvim starship atuin lazygit

# The machine policy: work or personal (minimal: the small utility-host profile on personal rules).
PROFILE ?=
# Workload selection is distinct from the personal/work machine policy.
# Empty means "use the remembered selection, then the default" (scripts/profiles.py).
PROFILES ?=
TOOLS ?=
CONFIGS ?=
ADD ?=
SKIP ?=
MACOS_SKIP ?=
WORK_APPROVED ?= 0
export PACKAGES PROFILE PROFILES TOOLS CONFIGS ADD WORK_APPROVED SKIP MACOS_SKIP YES FRESH MACOS_APPLY

.PHONY: help bootstrap dev-check stow unstow macos macos-plan touchid guide cheatsheet \
	health profiles plan install check-profile \
	setup configure verify update help-guest

help:
	@echo "Setup (docs/install.md)"
	@echo "make setup       interactive: profiles, foundation, tools, configuration; shows the plan, then applies"
	@echo "                 automation: make setup YES=1 PROFILE=personal PROFILES='web mobile' [MACOS_APPLY=0]"
	@echo "                 add later: make setup ADD='aws mobile'   start over: FRESH=1"
	@echo "make plan        read-only resolved plan: packages, configuration, macOS (uses the saved selection)"
	@echo "make install     packages and runtimes only"
	@echo "make configure   link curated configuration for selected or already installed tools"
	@echo "                 CONFIGS=lazygit adds one; SKIP=config:nvim excludes one"
	@echo "make verify      packages, configuration links and Git identity (read-only)"
	@echo "make profiles    list profiles, foundation, tool categories and configurations"
	@echo "                 PROFILE=personal|work|minimal PROFILES='web backend' TOOLS='aws containers'"
	@echo "                 SKIP='atuin macos' (omit; nothing is uninstalled; 'none' clears a saved list)"
	@echo "make check-profile  package inventory only (read-only)"
	@echo "make update       upgrade the selected packages (review first); all of Homebrew without a saved selection"
	@echo "make bootstrap    prerequisites only: Command Line Tools and pinned Homebrew (setup runs this itself)"
	@echo ""
	@echo "Isolated agent guest, AI tools and VMs are separate from setup: make help-guest"
	@echo ""
	@echo "Other"
	@echo "make stow         symlink dotfiles into \$$HOME (default: $(PACKAGES)); make configure is the usual way"
	@echo "make unstow       remove those symlinks"
	@echo "make dev-check    compile/run smoke tests for the selected native runtimes"
	@echo "make health       read-only disk, worktree, container and VM inventory"
	@echo "make guide        open the terminal cheat sheets (GitHub Pages)"
	@echo "make cheatsheet   one-page shortcut sheet in the terminal (offline; printable on the site)"
	@echo "make macos-plan   preview curated macOS user preferences for the saved selection (read-only)"
	@echo "make macos        back up and apply them (setup applies them only the first time) — run yourself"
	@echo "                 MACOS_SKIP='dock text' preserves those preference groups"
	@echo "make touchid      enable Touch ID for sudo — run yourself"
	@echo ""

# Optional and independent of `make setup` (Lima itself is a tool you can select there).
help-guest:
	@echo "Isolated agent guest (docs/isolated-development.md, docs/development-modes.md)"
	@echo "Lima and UTM are installed like any tool: make setup (TOOLS=lima, TOOLS=utm)"
	@echo "scripts/devctl    up | status | shell | run | exec | archive | stop | qualify"
	@echo "make ai-toolkit   inspect native AI tools (ARGS=status; AI_TOOLKIT_LIMA=1 for guest)"
	@echo "make ai-pilot     native pilot inventory (ARGS=plan); no rollout"
	@echo "make ai-benchmark benchmark plan (ARGS=plan); no model calls"
	@echo "make agent-sandbox  merge Claude sandbox; saved Personal Mac allows GitHub CLI reads"

profiles:
	@python3 -B scripts/profiles.py profiles

plan install configure setup verify check-profile:
	@python3 -B scripts/profiles.py $@

agent-sandbox:
	python3 scripts/agent_sandbox.py

update:
	@python3 -B scripts/profiles.py update

dev-check:
	bash scripts/native_runtimes.sh check

# Prepare/link only the selected packages; Zsh requires a Zsh login shell on Mac.
stow:
	bash scripts/stow_dotfiles.sh

unstow:
	stow --dir=stow --target="$(HOME)" --no-folding --ignore='(^|/)identity-(personal|work)\.gitconfig$$' --ignore='(^|/)allowed_signers$$' --delete $(PACKAGES)

bootstrap:
	/bin/bash -p scripts/bootstrap.sh

# Uses the saved selection (machine, profiles, MACOS_SKIP); variables given now take precedence.
macos macos-plan:
	@python3 -B scripts/profiles.py $@

touchid:
	bash scripts/touchid_sudo.sh

health:
	bash scripts/health.sh

guide:
	open https://mahboobmonnamd.github.io/system-setup/tools/

# Same file as the printable site page; front matter stripped, shown with bat when available.
cheatsheet:
	@awk 'NR==1 && /^---$$/ {skip=1; next} skip && /^---$$/ {skip=0; next} !skip' site/src/content/docs/tools/cheatsheet.md | \
		{ if command -v bat >/dev/null 2>&1; then bat --language=markdown --style=plain --paging=auto; else less -FRX; fi; }

# Guest tools are installed during provisioning; activation remains explicit.
.PHONY: ai-toolkit
ai-toolkit:
	@case "$(AI_TOOLKIT_LIMA)" in ""|0|1) ;; *) echo "AI_TOOLKIT_LIMA must be 0 or 1" >&2; exit 2;; esac
	@case "$(AI_TOOLKIT_NATIVE)" in ""|0|1) ;; *) echo "AI_TOOLKIT_NATIVE must be 0 or 1" >&2; exit 2;; esac
	@if [ "$(AI_TOOLKIT_LIMA)" = 1 ]; then \
		if [ "$$(uname -s)" != Darwin ] || [ "$(AI_TOOLKIT_NATIVE)" = 1 ]; then echo "AI_TOOLKIT_LIMA=1 requires a Mac host and no AI_TOOLKIT_NATIVE=1" >&2; exit 2; fi; \
		scripts/devctl exec -- /usr/local/bin/ai-toolkit $(or $(ARGS),status); \
	else bash scripts/ai_toolkit.sh $(or $(ARGS),status); fi

# Explicit native-only qualification; never provision Lima or activate clients globally.
.PHONY: ai-pilot ai-benchmark
ai-pilot:
	python3 -I scripts/ai_pilot.py $(or $(ARGS),plan)
ai-benchmark:
	python3 -I scripts/ai_benchmark.py $(or $(ARGS),plan)
