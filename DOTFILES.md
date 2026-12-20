# Host terminal dotfiles

Optional settings for the human-operated macOS shell. Coding agents run in the [managed guest](docs/install.md#4-lima-for-linux-agents-optional), not here.

Each folder under `stow/` mirrors `$HOME`. `make setup` (or `make configure`) resolves and links the curated packages for your selected or already installed tools: `git`, `ssh`, `git-delta`, `zsh`, `nvim`, `starship`, `atuin`, `lazygit`. The older `make dotfiles` installs `brew/Brewfile.shell` and links the default shell packages. Seyal is installed by the host bundle; Herdr and its configuration are provisioned inside Lima. `ssh` and `finicky` are opt-in: `make stow PACKAGES="ssh finicky"`. On Mac, Zsh linking and fzf-git setup require Zsh as the configured login shell; other shells are not changed. Stow prepares only selected package directories (SSH is untouched unless selected). The Kubernetes and Docker keybindings below need `make dev` and a Docker engine.

**Rule:** no alias ever shadows a standard command (cat/ls/grep/find behave exactly as on any machine). Modern tools are used by their own names.

The earlier full-access host setup (broad Brewfiles, host agent clients, `legacy-*` targets) was removed. It remains readable at commit `debe085e348bda5540ac1e51e15078b4f7a739a7`.

## Daily drivers

**Muscle-memory guide:** [live on GitHub Pages](https://mahboobmonnamd.github.io/system-setup/)
· local: [`docs/guide/index.html`](docs/guide/index.html) (`make guide`).
Separate pages for shell, [fzf-git (printable)](docs/guide/fzf-git.html), guest Herdr, nvim, lazygit, lazydocker, yazi, k9s, git, and Obsidian.
It starts with a progressive path and points to each tool's built-in help.

| Command | What |
|---|---|
| `z <name>` | jump to any directory you've visited (zoxide) |
| `Ctrl-R` | fuzzy-search all shell history (atuin) |
| `Ctrl-T` / `Alt-C` | fuzzy-pick files / cd into dirs with preview (fzf) |
| `hn` / `ha` / `hl` / `hk` / `hksv` | Herdr session new-or-attach / attach / list / stop / stop server |
| `hr` / `hrr` | Herdr default attach / reload config |
| `ll` / `la` / `lt` | rich file listing / all / tree (eza) |
| `lg` | lazygit — full git TUI |
| `lzd` | lazydocker |
| `y` | yazi file manager (Lima; optional Mac via `brew install yazi`) |
| `k` / `kcc` / `kgp` | kubecolor kubectl / current-context / get pods |
| `tldr <cmd>` | community cheatsheet for any command |
| `reload` | apply shell config edits |
| `Ctrl-G b / h / f` | fzf-pick git branches / hashes / tracked, changed or untracked files into the command line (Mac) |
| `git switch` + space, then Ctrl-G b | choose a branch; Enter inserts it, Enter again runs the command |
| `gpr` / `gundo` | create PR with gh / soft-undo last commit(s) |
| `obs` / `odaily` / `ocd` / `obsync` | open vault / today’s note / jump to vault / backup vault |

On macOS, `make shell-tools` installs Homebrew-managed shell plugins and a checksum-pinned [fzf-git.sh](https://github.com/junegunn/fzf-git.sh/tree/57ef995e245923ae05721e876c42100a1896ad6c) (MIT) script. Plugins and fzf-git are sourced locally; no plugin manager or plugin downloads at shell startup. Starship is retained; the Mac prompt avoids repeated host identity subprocesses. `make dotfiles` also links the configuration. Lima's existing package and shell setup is unchanged.

The shell also *trains* you: type a command that has an alias and
`you-should-use` prints the shorter form until it sticks.

## Obsidian (personal)

Your notes vault is a private git repository kept outside this tree, by default
`~/Documents/Notes`. The app is installed by `make personal`. To use another
vault or daily-note folder, export `OBSIDIAN_VAULT` and `OBSIDIAN_DAILY_DIR` in the
ignored `~/.config/zsh/env.local.zsh` (see `env.local.zsh.example`).

`make obsidian-sync` is for the personal vault only: it pushes to a private GitHub
repository, so never point it at a work vault. Keep Obsidian's Restricted mode on
(no community plugins).

After `make stow`:

| Command | What it does |
|---|---|
| `obs` | Open the vault in Obsidian |
| `odaily` | Open today’s daily note |
| `ocd` | cd into the vault |
| `obsync` | Commit and push the vault to GitHub |

Turn on hourly backup with `make obsidian-sync-install`. It records the vault
path set at install time, so install again after moving the vault. A sync agent
installed by an earlier revision has another label and no recorded path: unload
it, delete its plist from `~/Library/LaunchAgents`, then install again. Short
cheat sheet: [`docs/guide/obsidian.html`](docs/guide/obsidian.html).

## Seyal and Herdr (host / guest)

Seyal is the macOS terminal client. Herdr is installed inside the Lima Linux guest for persistent agent sessions; system-setup does not install or configure Herdr on macOS. The guest Herdr configuration is sourced from `stow/herdr/.config/herdr/config.toml`.

Use Herdr's defaults inside the guest. Press `Ctrl-b ?` for help and `herdr --default-config` to inspect its settings.

| Key | Herdr action in the guest |
|---|---|
| `Ctrl-b c` / `Ctrl-b 1..9` | new tab / switch tab |
| `Ctrl-b v` / `Ctrl-b -` | split right / down |
| `Ctrl-b h/j/k/l` | focus pane |
| `Ctrl-b r` | resize mode |
| `Ctrl-b w` / `Ctrl-b g` | workspace picker / go to |
| `Ctrl-b o` | jump to the notification target |
| `Ctrl-b [` | copy mode |
| `Ctrl-b q` | detach |
| `Ctrl-b t` | scratch terminal popup |

## Neovim — LazyVim

Keys are LazyVim's own. Learn them from inside: run `:Tutor` once, pause after
`<Space>` for the which-key menu, and search every keymap with `<Space>sk`.

| Key | Action |
|---|---|
| `<Space><Space>` | fuzzy-find files |
| `<Space>/` | grep across the project |
| `<Space>e` | file explorer |
| `<Space>gg` | lazygit inside nvim |
| `Ctrl-s` | save |
| `Shift-h/l` | previous / next buffer |
| `Ctrl-h/j/k/l` | move between splits |

Claude Code integration is off. To opt in on a Mac that runs agents in
[sandboxed host mode](docs/development-modes.md#sandboxed-host-agents), enable
`ai.claudecode` in `:LazyExtras`. Its editor tools act inside Neovim, outside the
agent's command sandbox. Never forward its port into the guest.

Language support (LSP, formatting, debugging) comes from LazyVim extras —
TypeScript, Go, Rust, Python, YAML, Docker, JSON, Markdown — configured in
`stow/nvim/.config/nvim/lazyvim.json`. Servers auto-install on first launch.

## Git — multi-account identities

The **clone URL** decides the identity (name/email/SSH key), not the folder:

```sh
git clone git@github.com:you/repo.git            # personal
git clone git@github.com-work:org/repo.git       # work
git whoami                                       # confirm active identity
```

Two accounts (personal / work), each with its own SSH key
and name/email. `scripts/git_setup.sh [profiles...]` or `--all` generates keys
and identity files interactively (re-runnable — it shows current values and
lets you confirm or change them). Real identities are gitignored; there's
deliberately no global user.name — a repo matching no rule fails loudly instead
of committing as the wrong author. Identities bind to **SSH** remotes
(`git@github.com-work:...`); HTTPS remotes won't match and commits fail until
you switch the remote to the SSH alias. Diffs use delta; `git lg` for graph
log; `git undo` un-commits keeping changes.

### Always-on git safety (passive — nothing to remember)

- **Secret guard**: every new clone/init gets a pre-commit hook (via
  `init.templateDir`) that runs **gitleaks** on staged changes and blocks
  commits containing API keys/tokens. Existing repo? Run `git init` inside it
  once to adopt the hook. False positive? `git commit --no-verify`.
- **Signed commits**: each identity signs with its SSH key (`gpg.format=ssh`)
  — commits show **Verified** on GitHub. Upload each public key twice: as an
  *Authentication Key* AND a *Signing Key* (git_setup.sh reminds you).
  Signing turns on per-identity, so a fresh machine can commit before keys exist.
- **Global gitignore** (`~/.config/git/ignore`): `.DS_Store`, `.env.local`,
  editor junk excluded from every repo automatically.

## Install when needed (deliberately NOT installed)

Policy: tools get installed when a real need appears, not "just in case".
Everything below is one command away and license-safe for work; move it into
the Brewfile once it earns frequent use.

| Need | Install |
|---|---|
| Terraform linting | `brew install tflint` (OpenTofu itself comes with `make dev`) |
| Scan image/IaC for CVEs & secrets | `brew install trivy` |
| Dockerfile linting | `brew install hadolint` |
| Validate k8s manifests offline | `brew install kubeconform` |
| Cluster sanity audit | `brew install popeye` |
| Encrypt secrets in a git repo (GitOps) | `brew install sops age` (already in `make personal`) |
| Shared per-project git hooks | `brew install lefthook` |
| Large files in a repo | `brew install git-lfs && git lfs install` |
| Release Go binaries | `brew install goreleaser` |
| Rust watch-mode / faster tests | `brew install bacon cargo-nextest` |
| Node package manager | `brew install pnpm` (or `bun`) |
| Postman-style API TUI | `uv tool install posting` |
| Database TUI | `brew install lazysql` |
| gRPC / websocket testing | `brew install grpcurl websocat` |
| Local HTTPS certs | `brew install mkcert` |
| Quick tunnel to localhost | `brew install cloudflared` |

(`delve` and `ruff` are absent on purpose — Mason inside Neovim installs its
own copies for debugging/linting.)

## Machine-specific packages

`brew/Brewfile.local` (gitignored) holds entries that shouldn't be public —
mainly Mac App Store apps, whose numeric IDs are account-specific. Copy
`Brewfile.local.example` to `Brewfile.local`, uncomment the apps you want, and
`make shell-tools` installs them after `Brewfile.shell`.

## Containers & k8s

Development containers run rootless in the guest. On a personal Mac, `make personal` installs OrbStack. A company laptop uses Colima from `make work` instead, once IT approves a VM. Never expose an engine socket to a guest or agent.

## Mac-level setup

Deliberately minimal: Spotlight stays as the launcher.

- **Loop** (default personal install; work opt-in) — window snapping; needs
  Accessibility permission
- `make macos-plan` / `make macos` — preview then explicitly back up and apply
  original curated developer preferences, including fast repeat, trackpad gestures,
  Finder, Dock geometry and clipboard screenshots; use group skips or
  individual overrides. Pinned apps and hot corners remain optional. Every
  successful command is printed; see [curated macOS preferences](docs/install.md#curated-macos-preferences).
- `make touchid` — Touch ID for sudo (update-safe via /etc/pam.d/sudo_local)

## Finicky (browser routing)

Set Finicky as the default browser (System Settings > Desktop & Dock). It then
routes each link by rule — config in `stow/finicky/.config/finicky/finicky.js`.
The starter sends everything to **Browserino** (the per-click picker). Finicky is a commented line
in both machine manifests and Browserino is in neither; set `defaultBrowser` to `"Safari"` or your browser if you
opt in to Finicky without Browserino. Add private-domain rules locally; keep them out of
the public repo.


## Repo layout

```
Makefile            bootstrap / opt-in bundles / stow / add / guide entry points
brew/               Brewfile.{host,dev,vm,shell,work,personal} and local.example
stow/               shell and application configuration packages, including Herdr config for Lima
scripts/devctl      the agent guest: up, status, shell, exec, stop
agents/             guest agent roles and optional macOS host sandbox settings
docs/guide/         HTML learning path and cheatsheets (make guide)
scripts/brew_add.sh   make add — install a pkg and record it in a Brewfile
scripts/git_setup.sh  interactive ssh-key + git-identity bootstrap
```

Machine-local secrets: `~/.config/zsh/env.local.zsh` and
`~/.ssh/config.local` (both gitignored, sourced/Included automatically).
