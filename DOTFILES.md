# Host terminal dotfiles

Optional settings for the human-operated macOS shell. Coding agents run in the [managed guest](README.md), not here.

Each folder under `stow/` mirrors `$HOME`. `make dotfiles` installs `brew/Brewfile.shell` and links the default packages; `make host-config` links only the cmux and Herdr configs and the Ghostty-format terminal settings cmux reads, and needs no extra tools. `ssh`, `tmux` and `finicky` are opt-in: `make stow PACKAGES="ssh tmux"`. The Kubernetes and Docker keybindings below need `make dev` and a Docker engine. Herdr is the multiplexer; tmux and sesh are not installed, so their aliases and keys apply only after `brew install tmux sesh && make stow PACKAGES=tmux`.

**Rule:** no alias ever shadows a standard command (cat/ls/grep/find behave exactly as on any machine). Modern tools are used by their own names.

The earlier full-access host setup (broad Brewfiles, host agent clients, `legacy-*` targets) was removed. It remains readable at commit `debe085e348bda5540ac1e51e15078b4f7a739a7`.

## Daily drivers

**Muscle-memory guide:** [live on GitHub Pages](https://mahboobmonnamd.github.io/system-setup/)
· local: [`docs/guide/index.html`](docs/guide/index.html) (`make guide`).
Separate pages for cmux, shell, Herdr, nvim, lazygit, lazydocker, yazi, k9s, git, Obsidian,
and tmux (opt-in). It starts with a progressive path and points to each tool's built-in help.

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

## cmux + Herdr (agent-first)

**cmux** is the terminal (tabs, splits, notifications, sidebar). **Herdr** is the
multiplexer (persistent agent panes, blocked/working/idle). `make bootstrap`
installs both and `make host-config` links their settings. For agent work run
Herdr **inside** the guest (see the [daily workflow](docs/operating-guide.md#daily-use)). Herdr
on the Mac is for your own terminal work only: it [writes the clipboard without
asking](docs/operating-guide.md#terminal-clipboard).

Shortcuts are each tool's defaults, so their built-in help and upstream
documentation match this machine.

| Where | Help |
|---|---|
| cmux | `Cmd+Shift+P` command palette; Settings > Keyboard Shortcuts; hold `Cmd` for hint chips |
| Herdr | `Ctrl-b ?`; `herdr --default-config` |

| Key | Action |
|---|---|
| `Cmd+T` / `Cmd+D` / `Cmd+Shift+D` | cmux: new tab / split right / split down |
| `Cmd+I` / `Cmd+Shift+U` | cmux: notifications / latest unread |
| `Ctrl-b c` / `Ctrl-b 1..9` | Herdr: new tab / switch tab |
| `Ctrl-b v` / `Ctrl-b -` | split right / down |
| `Ctrl-b h/j/k/l` | focus pane |
| `Ctrl-b r` | resize mode |
| `Ctrl-b w` / `Ctrl-b g` | workspace picker / go to |
| `Ctrl-b o` | jump to the notification target |
| `Ctrl-b [` | copy mode |
| `Ctrl-b q` | detach |
| `Ctrl-b t` | scratch terminal popup (the one added binding) |

### Terminal settings

`stow/ghostty/.config/ghostty/config` is the Ghostty-format file cmux reads for
theme, font, scrollback, shell integration (`Cmd+Up/Down` jumps between prompts)
and clipboard rules. Setup no longer installs the standalone Ghostty app.

## tmux, opt-in — prefix is the default `Ctrl-b`

Not installed by any target: `brew install tmux sesh && make stow PACKAGES=tmux`.

Sessions from the shell: `tn name` / `ta name` / `tl` / `tk name`, or `tm`
for the sesh fuzzy picker. Inside tmux, `Ctrl-b T` is the same picker.

| Key / command | Action |
|---|---|
| `tn work` / `ta work` / `tl` / `tk work` | new / attach / list / kill session |
| `tm` | sesh picker from the shell |
| `Ctrl-b c` / `Ctrl-b 1..9` | new window / switch window (not panes) |
| `Ctrl-b \|` / `Ctrl-b -` | split right / down (keeps current dir) |
| `Ctrl-h/j/k/l` | move across panes AND nvim splits (no prefix) |
| `Ctrl-b q` then bare `1..9` | pane numbers → jump (**not** `Ctrl-b 1..9`) |
| `Ctrl-b H/J/K/L` | resize pane by 5 |
| `Ctrl-b T` | **sesh session picker** — fzf over sessions + zoxide dirs |
| `Ctrl-b o` | jump to last sesh session |
| `Ctrl-b s` / `(`/`)` | session tree / prev / next session |
| `Ctrl-b N` | window/pane tree |
| `Ctrl-b d` | detach; `ta <name>` to return |
| `Ctrl-b r` / `Ctrl-b I` | reload config / install plugins |
| *(no key)* activity / bell | background windows highlight |
| `Shift+Enter` in Claude/Codex | newline (needs `extended-keys`; after stow run `tmux kill-server`) |

Sessions auto-save every 15 min (resurrect+continuum). Auto-restore is off
to avoid a bare `tmux` race; restore manually with `Ctrl-b Ctrl-r`.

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
| `Ctrl-h/j/k/l` | move between splits (and tmux panes, inside tmux) |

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

- **Loop** (default personal install; work opt-in) — window snapping; needs
  Accessibility permission
- `make macos` — keyboard (fast repeat, no press-and-hold popup — vital for
  vim), tap-to-click, three-finger drag, Finder path/status bars + list view,
  Dock always shown with instant reveal settings, screenshots to ~/Screenshots. Run it yourself; log out/in after.
- `make touchid` — Touch ID for sudo (update-safe via /etc/pam.d/sudo_local)

## Repo layout

```
Makefile            bootstrap / opt-in bundles / stow / add / guide entry points
brew/               Brewfile.{host,dev,vm,shell,work,personal} and local.example
stow/               one package per tool: zsh, starship, ghostty (read by cmux), cmux,
                    herdr, git, lazygit, tmux, nvim, atuin, ssh, finicky
scripts/devctl      the agent guest: up, status, shell, run, exec, archive, stop
scripts/workspace.py  guest-workspace, installed in the guest
scripts/host_config.sh  make host-config
agents/             sandboxed-host settings for Claude Code and Codex
docs/guide/         HTML learning path and cheatsheets (make guide)
scripts/brew_add.sh   make add — install a pkg and record it in a Brewfile
scripts/git_setup.sh  interactive ssh-key + git-identity bootstrap
```

Machine-local secrets: `~/.config/zsh/env.local.zsh` and
`~/.ssh/config.local` (both gitignored, sourced/Included automatically).
