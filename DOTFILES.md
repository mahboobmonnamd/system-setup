# Host terminal dotfiles

Optional settings for the human-operated macOS shell. Coding agents run in the [managed guest](README.md), not here.

Each folder under `stow/` mirrors `$HOME`. `make dotfiles` installs `brew/Brewfile.shell` and links the default packages; `make host-config` links only the cmux, Herdr (with its pane-numbers plugin) and Ghostty configs and needs no extra tools. `ssh`, `tmux` and `finicky` are opt-in: `make stow PACKAGES="ssh tmux"`. The Kubernetes and Docker keybindings below need `make dev` and a Docker engine. Herdr is the multiplexer; tmux and sesh are not installed, so their aliases and keys apply only after `brew install tmux sesh && make stow PACKAGES=tmux`.

**Rule:** no alias ever shadows a standard command (cat/ls/grep/find behave exactly as on any machine). Modern tools are used by their own names.

The earlier full-access host setup (broad Brewfiles, host agent clients, `legacy-*` targets) was removed. It remains readable at commit `debe085e348bda5540ac1e51e15078b4f7a739a7`.

## Daily drivers

**Muscle-memory guide:** [live on GitHub Pages](https://mahboobmonnamd.github.io/system-setup/)
· local: [`docs/guide/index.html`](docs/guide/index.html) (`make guide`).
Separate pages for shell, herdr/cmux, nvim, lazygit, lazydocker, yazi, k9s, git, Obsidian,
tmux (opt-in) and Ghostty with keybinds and drills from *this* setup.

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
| `y` | yazi file manager (exits into the browsed dir) |
| `k` / `kcc` / `kgp` | kubecolor kubectl / current-context / get pods |
| `tldr <cmd>` | community cheatsheet for any command |
| `reload` | apply shell config edits |
| `Ctrl-G Ctrl-B / -H / -F` | fzf-pick git branches / hashes / changed files into the command line |
| `gco-fzf` / `gbd-fzf` | checkout / delete branches via fzf |
| `gpr` / `gundo` | create PR with gh / soft-undo last commit(s) |
| `Esc Esc` | prepend sudo to the current/previous command |
| `obs` / `odaily` / `ocd` / `obsync` | open vault / today’s note / jump to vault / backup vault |

The shell also *trains* you: type a command that has an alias and
`you-should-use` prints the shorter form until it sticks.

## Obsidian (personal)

Your notes vault is a private git repository kept outside this tree, by default
`~/Documents/Notes`. The app is installed by `make personal`. To use another
vault or daily-note folder, export `OBSIDIAN_VAULT` and `OBSIDIAN_DAILY_DIR` in the
ignored `~/.config/zsh/env.local.zsh` (see `env.local.zsh.example`).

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

## Ghostty (terminal)

Config: `stow/ghostty/.config/ghostty/config`. JetBrains Mono Nerd Font,
Latte light theme, slight blur. **Cmd+Opt+`** from anywhere = quake-style
dropdown terminal (Cmd+` stays as macOS same-app window switch). Cmd+Up/Down
jumps between past prompts (shell integration). cmux also reads this file for
`surface-tab-bar-font-size` / `sidebar-font-size` (14pt).

## cmux + Herdr (agent-first)

**cmux** is the terminal (libghostty: agent tabs, notifications, sidebar).
**Herdr** is the multiplexer (persistent agent panes, blocked/working/idle).
`make bootstrap` installs both and `make host-config` links their settings. For agent work run Herdr **inside** the guest (see the [daily workflow](README.md#daily-use)); the host Herdr is for human terminal sessions.

Theme: **Catppuccin Latte**, peach active-pane border (`#fe640b`), bottom
tab bar so `Ctrl-a` shows a **PREFIX** hint. Keys match tmux (diffs called
out below and in `docs/guide/herdr.html` / `tmux.html`):

| Key / command | Action |
|---|---|
| `hr` / `herdr` | attach default, or fzf-pick when multiple sessions exist |
| `hn agents` / `ha agents` | create-or-attach / attach named session (`--session`) |
| `hl` / `hk agents` / `hksv` | list / stop named session / stop server |
| `hrr` | reload Herdr config |
| `Ctrl-a c` / `1..9` | new tab / switch tab (not panes) |
| `Ctrl-a \|` / `Ctrl-a -` | split right / down |
| `Ctrl-a h/j/k/l` | focus pane |
| `Ctrl-a q` then bare `1..9` | pane numbers → jump (**not** `Ctrl-a 1..9`) |
| `Ctrl-a H/J/K/L` | resize pane |
| `Ctrl-a T` | goto picker (sesh-like) |
| `Ctrl-a s` | workspace picker |
| `Ctrl-a N` | **new workspace** (**diff:** tmux = window/pane tree) |
| `Ctrl-a o` | last focused pane (**diff:** tmux = last sesh) |
| `Ctrl-a u` | jump to blocked / needs-input agent (**diff:** tmux has no twin; cmux uses `Cmd+Shift+U` for outer tabs) |
| `Ctrl-a d` | detach |
| `Ctrl-a r` | reload config |
| `Cmd+I` / `Cmd+Shift+U` | cmux notifications / jump to unread tab (**diff:** tmux activity/bell; inside Herdr prefer `Ctrl-a u`) |

## tmux, opt-in — prefix is `Ctrl-a` (classic / non-agent)

Not installed by any target: `brew install tmux sesh && make stow PACKAGES=tmux`.

Sessions from the shell: `tn name` / `ta name` / `tl` / `tk name`, or `tm`
for the sesh fuzzy picker. Inside tmux, `Ctrl-a T` is the same picker.

| Key / command | Action |
|---|---|
| `tn work` / `ta work` / `tl` / `tk work` | new / attach / list / kill session |
| `tm` | sesh picker from the shell |
| `Ctrl-a c` / `Ctrl-a 1..9` | new window / switch window (not panes) |
| `Ctrl-a \|` / `Ctrl-a -` | split right / down (keeps current dir) |
| `Ctrl-h/j/k/l` | move across panes AND nvim splits (no prefix) |
| `Ctrl-a q` then bare `1..9` | pane numbers → jump (**not** `Ctrl-a 1..9`) |
| `Ctrl-a H/J/K/L` | resize pane by 5 |
| `Ctrl-a T` | **sesh session picker** — fzf over sessions + zoxide dirs |
| `Ctrl-a o` | jump to last sesh session (**diff:** Herdr = last pane) |
| `Ctrl-a s` / `(`/`)` | session tree / prev / next session |
| `Ctrl-a N` | window/pane tree (**diff:** Herdr = new workspace) |
| `Ctrl-a d` | detach; `ta <name>` to return |
| `Ctrl-a r` / `Ctrl-a I` | reload config / install plugins |
| *(no key)* activity / bell | background windows highlight (**diff:** Herdr `Ctrl-a u` · cmux `Cmd+I` / `Cmd+Shift+U`) |
| `Shift+Enter` in Claude/Codex | newline (needs `extended-keys`; after stow run `tmux kill-server`) |

Sessions auto-save every 15 min (resurrect+continuum). Auto-restore is off
to avoid a bare `tmux` race; restore manually with `Ctrl-a Ctrl-r`.

## Neovim — LazyVim

`<Space>` is the leader; pressing it shows a menu of everything.

| Key | Action |
|---|---|
| `<Space><Space>` | fuzzy-find files |
| `<Space>/` | grep across the project |
| `<Space>e` | file explorer |
| `<Space>gg` | lazygit inside nvim |
| `jk` | exit insert mode |
| `<Space>w` | save |
| `Shift-h/l` | previous / next buffer |
| `Ctrl-h/j/k/l` | move across nvim splits ↔ tmux panes |

Language support (LSP, formatting, debugging) comes from LazyVim extras —
TypeScript, Go, Rust, Python, YAML, Docker, JSON, Markdown — configured in
`stow/nvim/.config/nvim/lazyvim.json`. Servers auto-install on first launch.

## Git — multi-account identities

The **clone URL** decides the identity (name/email/SSH key), not the folder:

```sh
git clone git@github.com:you/repo.git            # personal
git clone git@github.com-work:org/repo.git       # work
git clone git@github.com-freelance:c/repo.git    # freelance
git clone git@github.com-oss:proj/repo.git       # open-source
git whoami                                       # confirm active identity
```

Four accounts (personal / work / freelance / oss), each with its own SSH key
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

## Finicky (browser routing)

Set Finicky as the default browser (System Settings > Desktop & Dock). It then
routes each link by rule — config in `stow/finicky/.config/finicky/finicky.js`.
The starter sends everything to **Browserino** (the per-click picker). Finicky is a commented line
in both machine manifests and Browserino is in neither; set `defaultBrowser` to `"Safari"` or your browser if you
opt in to Finicky without Browserino. Add private-domain rules locally; keep them out of
the public repo.

## Machine-specific packages

`brew/Brewfile.local` (gitignored) holds entries that shouldn't be public —
mainly Mac App Store apps, whose numeric IDs are account-specific. Copy
`Brewfile.local.example` to `Brewfile.local`, uncomment the apps you want, and
`make shell-tools` installs them after `Brewfile.shell`.

## Containers & k8s

Development containers run rootless in the guest. On a personal Mac, `make personal` installs OrbStack. A company laptop uses Colima from `make work` instead, once IT approves a VM. Never expose an engine socket to a guest or agent.

## Mac-level setup

Deliberately minimal: Spotlight stays as the launcher.

- **Loop** (commented in both machine manifests) — window snapping; needs
  Accessibility permission
- `make macos` — keyboard (fast repeat, no press-and-hold popup — vital for
  vim), tap-to-click, three-finger drag, Finder path/status bars + list view,
  Dock always shown with instant reveal settings, screenshots to ~/Screenshots. Run it yourself; log out/in after.
- `make touchid` — Touch ID for sudo (update-safe via /etc/pam.d/sudo_local)

## Repo layout

```
Makefile            bootstrap / opt-in bundles / stow / add / guide entry points
brew/               Brewfile.{host,dev,vm,shell,work,personal} and local.example
stow/               one package per tool: zsh, starship, ghostty, cmux,
                    herdr, git, lazygit, tmux, nvim, atuin, ssh, finicky
scripts/devctl      the agent guest: up, status, shell, run, exec, archive, stop
scripts/workspace.py  guest-workspace, installed in the guest
scripts/host_config.sh  make host-config
agents/             sandboxed-host settings for Claude Code and Codex
docs/guide/         HTML muscle-memory cheatsheets (make guide)
scripts/brew_add.sh   make add — install a pkg and record it in a Brewfile
scripts/git_setup.sh  interactive ssh-key + git-identity bootstrap
```

Machine-local secrets: `~/.config/zsh/env.local.zsh` and
`~/.ssh/config.local` (both gitignored, sourced/Included automatically).
