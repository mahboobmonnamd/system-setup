# Application decisions

Default rule: the Mac holds a hypervisor, a terminal and what a person operates by hand. Anything that executes project code or runs an autonomous agent belongs in the guest. Nothing here uninstalls software from an existing Mac; it only changes what a fresh install brings back.

## Maintained manifests

| Manifest | Installed by | Contents |
|---|---|---|
| `Brewfile.host` | `make bootstrap` | lima, herdr, cmux |
| `Brewfile.shell` | `make dotfiles` | terminal tools used by the dotfiles, Ghostty, one font |
| `Brewfile.apps` | `make apps` | bitwarden, brave-browser, obsidian; others commented |
| `Brewfile.platform` | `make platform` | orbstack, age, sops, restic, rclone |
| `Brewfile.local` | automatically with `shell-tools` | private, untracked additions |

## Dropped from the earlier base, personal and work manifests

| Entries | Reason | If needed again |
|---|---|---|
| antigravity, antigravity-cli, opencode, opencode-desktop, openclaw, terax, warp, cursor | Overlap with Claude Code, Codex, cmux and Herdr. A host agent can read everything the signed-in user can. | Run a command line agent in the guest after review. |
| claude, claude-code, codex, chatgpt | Agents moved to the guest, pinned by digest. Desktop chat is available in the browser. | A desktop client used purely for chat can be added to `Brewfile.local`; do not use its local code or file features. |
| beads, llmfit, github-mcp-server, ollama-app | Agent helpers and local models with no current host role. Models consume tens of GiB. | Guest, or a dedicated model host. |
| android-studio, cocoapods, ruby, lua, liblinear, mise, rustup, uv, zig, cmake, ninja, pkgconf, golangci-lint | Language runtimes and SDKs execute project code and grow unbounded caches. | Project toolchain or container in the guest. Xcode from the App Store only for a native requirement. |
| docker, docker-compose, docker-buildx, colima, vfkit, utm, lazydocker, dive | Several container and VM engines with separate disk images. | Rootless Podman in the guest; OrbStack through `make platform`. |
| kubernetes-cli, kubectx, kubecolor, k9s, helm, kind, stern, kustomize, krew, hashicorp/tap/terraform | Infrastructure administration with powerful credentials. OrbStack bundles kubectl for the platform role. | `Brewfile.local` on an operator machine. |
| tmux, sesh | Herdr covers multiplexing; the tmux config stays in `stow/tmux`. | `brew install tmux sesh`, then `make stow PACKAGES=tmux`. |
| shellcheck, shfmt, yamllint, markdownlint-cli2, pre-commit, just, hyperfine, watchexec, tokei, git-absorb, difftastic, fx, glow, xh, yq, sd, dust, duf, btop, procs, gping, tlrc, watch, wget, direnv, htop, fish, nmap | Convenience or project tooling. | `make add NAME=... TO=shell` for ones you use. |
| google-chrome, google-drive, discord, visual-studio-code, loop, finicky | Second browser, sync and messaging clients, window and URL helpers. | Commented lines in `Brewfile.apps`. |
| appcleaner, ngrok, raspberry-pi-imager, browserino, lock-my-keyboard, slack | Occasional utilities; ngrok publishes local services. | Install when the task arises. |

`direnv`, `mise` and similar shell hooks now activate only when the tool is present. The Neovim Claude integration was removed.

## The work profile

`Brewfile.work` and the `legacy-*` targets are gone. A work machine that still depends on them should stay on commit `debe085e348bda5540ac1e51e15078b4f7a739a7` until it gets its own reviewed manifest.

## Before the reset

`make check` lists installed packages that no manifest tracks. Software installed outside Homebrew does not appear; review `/Applications` and decide on each deliberately.
