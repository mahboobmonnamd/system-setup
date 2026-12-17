# Application decisions

Default rule: the Mac is a full development machine for the person. Autonomous agents run in the most contained mode the machine allows, chosen in [development modes](development-modes.md). Nothing here uninstalls software from an existing Mac; it only changes what a fresh install brings back.

## Which manifest goes on which Mac

| Manifest | Personal Mac | Company laptop | Contents |
|---|---|---|---|
| `Brewfile.host` | `make bootstrap` | `make bootstrap` | herdr, cmux |
| `Brewfile.dev` | `make dev` | `make dev` | VS Code, runtimes, linters, utilities, lazydocker, dive, Kubernetes |
| `Brewfile.vm` | `make vm` | only if local VMs are allowed | lima |
| `Brewfile.utm` | `make utm`, on demand | explicit IT approval only | UTM desktop OS testing |
| `Brewfile.shell` | `make dotfiles` | `make dotfiles` | terminal tools used by the dotfiles, one font |
| `Brewfile.personal` | `make personal` | never | bitwarden, brave-browser, obsidian, loop, claude (desktop), chatgpt (desktop), orbstack, age, sops, restic, rclone, opentofu; others commented |
| `Brewfile.work` | never | `make work` | Terraform; Colima with the Docker CLI, Compose and Buildx, and the other applications, stay commented until approved |
| `Brewfile.local` | with `make dotfiles` | with `make dotfiles` | private, untracked additions for that Mac |

`make check PROFILE=work` or `PROFILE=personal` lists installed packages that the chosen machine's manifests do not track.

## Business-use check, December 2026

This records what vendors' licences and terms said when read. It is not legal advice and it is not your employer's approval: company IT policy applies on top, including whether a local VM and autonomous agents are allowed at all. Check again before relying on it. The personal Mac is not constrained by this table.

| Software | Business use | Condition | Company laptop | Source |
|---|---|---|---|---|
| Lima | Free | Apache-2.0 | `make vm`, only if VMs are allowed | [licence](https://github.com/lima-vm/lima/blob/master/LICENSE) |
| Herdr | Free | Apache-2.0 from v0.8.0; earlier versions differed | host bundle | [licence](https://github.com/herdrdev/herdr/blob/master/LICENSE) |
| cmux | Free app | GPL-3.0-or-later; its server directories are BUSL-1.1 and need a commercial licence to self-host | host bundle | [licence](https://github.com/manaflow-ai/cmux/blob/main/LICENSE), [terms](https://cmux.com/terms-of-service) |
| Shell bundle tools | Free | Open-source licences reported by Homebrew or the repository | shell bundle | `brew info` |
| `Brewfile.dev` CLI tools | Free | Open-source licences reported by Homebrew | `make dev` | `brew info` |
| Colima; Docker CLI, Compose and Buildx | Free | MIT; the Docker clients are Apache-2.0 and need no Docker Desktop subscription. Colima runs a Lima VM, so it needs the same approval as `make vm` | commented until IT allows local VMs | [licence](https://github.com/abiosoft/colima/blob/main/LICENSE) |
| OpenTofu | Free | MPL-2.0 | `make personal` | [licence](https://github.com/opentofu/opentofu/blob/main/LICENSE) |
| Terraform | Allowed with conditions | BUSL-1.1: internal use is permitted, offering a competing hosted product is not; not open source | work profile; confirm employer approval | [licence](https://github.com/hashicorp/terraform/blob/main/LICENSE) |
| JetBrains Mono Nerd Font | Free | SIL OFL for the font; bundled icon sets were not audited | shell bundle | [licence](https://github.com/JetBrains/JetBrainsMono/blob/master/OFL.txt) |
| OrbStack | **Paid for commercial use** | The free tier follows the use, not the owner of the Mac: freelance, client or employer work needs a licence even on a personal machine. The pages also mention a US$10,000 yearly earnings threshold; do not read it as an exemption without checking the terms | excluded | [licensing](https://docs.orbstack.dev/licensing), [terms](https://docs.orbstack.dev/legal/terms) |
| Docker Desktop | Paid for many employers | Free commercially only under both 250 employees and US$10M revenue; government pays | excluded | [licence](https://docs.docker.com/subscription/desktop-license/) |
| Tailscale | **Paid for commercial use** | Personal plan is non-commercial | excluded | [pricing](https://tailscale.com/pricing) |
| Obsidian | Free | Commercial licence now optional. Core plugins only; a work vault belongs on employer-approved storage | commented | [licence](https://obsidian.md/license) |
| Google Chrome | Free | Google terms | commented | [enterprise](https://chromeenterprise.google/browser/download/) |
| Visual Studio Code | Free | Microsoft build licence allows commercial use; extensions differ | `make dev`; confirm employer approval | [FAQ](https://code.visualstudio.com/docs/supporting/faq) |
| Bitwarden | Allowed with conditions | Free or paid account, subject to terms; work secrets in a personal vault is a policy question | commented | [FAQ](https://bitwarden.com/help/billing-faqs/) |
| Loop, Finicky | Free | GPL-3.0, MIT | Loop default on personal; work opt-in; Finicky commented | [Loop](https://github.com/MrKai77/Loop/blob/develop/LICENSE), [Finicky](https://github.com/johnste/finicky/blob/main/LICENSE) |
| Brave | Apparently allowed | The terms grant a "personal, non-exclusive" licence with no non-commercial limit found, and Brave documents organisation-managed group policy and MDM deployment. No express business permission or support contract was found. The Group Policy article refused automated reading and was seen only in search excerpts | commented | [terms](https://brave.com/terms-of-use/), [group policy](https://support.brave.app/hc/en-us/articles/360039248271-Group-Policy) |
| Discord | Unclear | Licence is worded "personal"; no ban or permission found | excluded | [terms](https://discord.com/terms) |
| Google Drive, personal account | Unclear | Keep company data in an employer-managed account | excluded | [terms](https://policies.google.com/terms) |
| Slack | Not checked | Use the employer's workspace | commented | |
| age, sops, restic, rclone | Free | Open source; listed in the personal manifest, not needed for work | add if needed | `brew info` |

## Agent accounts for work

The guest installs the same Claude Code and Codex binaries on either Mac; which account you sign in with decides the terms.

- Claude Code: use an employer-provided Team, Enterprise or API account, which falls under [commercial terms](https://www.anthropic.com/legal/commercial-terms). Free, Pro and Max fall under [consumer terms](https://www.anthropic.com/legal/consumer-terms), where model training is a user setting. Consumer terms differ by region; read the version that applies to you before using one for work.
- Codex: the CLI is Apache-2.0. Use an employer-provided Business, Enterprise or API account. Individual ChatGPT plans [may train on content](https://openai.com/policies/how-your-data-is-used-to-improve-model-performance/) unless turned off.
- Never sign personal accounts into a work guest, or company accounts into the personal one.

## Dropped from the earlier base, personal and work manifests

| Entries | Reason | If needed again |
|---|---|---|
| antigravity, antigravity-cli, opencode, opencode-desktop, openclaw, terax, warp, cursor | Overlap with Claude Code, Codex, cmux and Herdr. A host agent can read everything the signed-in user can. | Run a command line agent in the guest after review. |
| claude-code, codex (host CLIs) | Commented out in the personal and work manifests; the guest has pinned copies. | Uncomment after applying the `agents/` sandbox settings. The `codex-app` desktop cask is discontinued; its replacement is the `chatgpt` cask, installed by `make personal`. |
| beads, llmfit, github-mcp-server, ollama-app | Agent helpers and local models with no current host role. Models consume tens of GiB. | Guest, or a dedicated model host. |
| android-studio, cocoapods, ruby, lua, liblinear, rustup, zig, cmake, ninja, pkgconf, golangci-lint | SDKs and toolchains with large caches; `mise` (in `make dev`) installs most per project. | `mise use`, or `make add NAME=... TO=dev`. Xcode from the App Store for native work. |
| vfkit | Extra VM engine. | Colima (`make work`) or OrbStack (`make personal`). |
| UTM | Restored only as an optional desktop OS testing tool, not a container or agent engine. | [Desktop VM testing](desktop-vms.md). Guest OS licences are separate. |
| podman, podman-desktop | A second engine family beside Docker; on the Mac it needs a Docker compatibility socket and its own VM tool | Colima, which reuses Lima and runs the Docker engine itself |
| rancher | An Electron app with k3s, heavier than Colima for the same Docker engine | Colima, or `kind` for a cluster |
| docker, docker-compose, docker-buildx in `make dev` | OrbStack bundles its own copies; with them a personal Mac had two of each | Listed beside Colima in `Brewfile.work` |
| krew | Plugin manager that downloads unreviewed binaries. | `make add NAME=krew TO=dev`. |
| ghostty | cmux embeds libghostty and reads the same settings file. The app's global quick-terminal key is not carried over | `brew install --cask ghostty`, or add it to `Brewfile.local` |
| claudecode.nvim (LazyVim extra) | It cannot reach the agent in the guest, and in host mode its editor tools run outside the agent's command sandbox | `:LazyExtras`, `ai.claudecode`, in sandboxed host mode |
| vim-herdr-navigation (`Ctrl-h/j/k/l` across Herdr and Neovim) | Its Herdr keys need a plugin, and Herdr's settings are shared with the guest, which has none, so the keys would be dead there and withheld from guest programs; on the Mac they take clear-screen and kill-line from every non-Vim pane | `Ctrl-b h/j/k/l` |
| pane-numbers Herdr plugin | Dead in the guest for the same reason, and its key is Herdr's default detach | `Ctrl-b h/j/k/l`, `Ctrl-b Tab` or the mouse |
| tokei, fx, glow, duf, procs, gping, watch, htop, fish, nmap | Rarely used, or duplicated by a kept tool. | `make add NAME=... TO=dev`. |
| google-chrome, google-drive, discord, finicky | Second browser, sync and messaging clients, window and URL helpers. | Commented lines in the machine manifests. |
| appcleaner, ngrok, raspberry-pi-imager, browserino | Occasional utilities; ngrok publishes local services. | Install when the task arises. |
| slack | Follows the employer's workspace. | Commented line in `Brewfile.work`. |

`direnv`, `mise` and similar shell hooks now activate only when the tool is present.

Restored in `make dev` after review: mise, uv, direnv, shellcheck, shfmt, pre-commit, yamllint, markdownlint-cli2, just, yq, sd, dust, btop, tlrc, wget, watchexec, hyperfine, difftastic, xh, git-absorb, lazydocker, dive, kubernetes-cli, kubecolor, kubectx, k9s, helm, kustomize, stern, kind, and profile-specific infrastructure tooling (OpenTofu for personal, Terraform for work). They are human-operated and hold your credentials; [development modes](development-modes.md) says how agents are kept away from them.

## Terminal and editor shortcuts

Shortcuts are the tools' defaults, so built-in help and upstream documentation match the machine. The earlier tmux-style Herdr keys, cmux overrides (repeats of its defaults, plus unbinding of `Ctrl+N`/`Ctrl+P`, which cmux claims only while its palette is open, and of `Cmd+[`/`Cmd+]`, which now move through cmux's focus history) and the Neovim `jk` and `<Space>w` mappings are gone; `<Space>w` hid LazyVim's window menu. The one addition is Herdr's scratch terminal on `Ctrl-b t`. Resizing moved from `prefix+H/J/K/L` to resize mode (`Ctrl-b r`). Opt-in tmux now uses its default `Ctrl-b` prefix.

## Knowledge management

Choice: Obsidian over a folder of plain Markdown, with core plugins only (daily notes, templates, properties and Bases for tables of projects, decisions, delegations, commitments and risks) and Restricted mode on. The files stay readable by any editor or agent. Community plugins stay off: they run code, and [a 2026 campaign](https://www.elastic.co/security-labs/phantom-in-the-vault) used plugin sync from a shared vault to run commands.

Logseq was not chosen: its Markdown edition now receives only security and dependency fixes, and the main edition stores a database whose Markdown export loses properties ([announcement](https://logseq.io/p/e3YDyX5AYr)). Cloud-first tools keep the data with the vendor.

Notes about people, performance and risks at work are the employer's data: keep them in a separate vault on approved storage, use only an employer-approved AI account on it, and never back it up with `make obsidian-sync`. The workspace design itself (structure, note types, templates, views, review rhythm, retention and AI workflow) is a separate piece of work.

## Earlier work profile

The previous `Brewfile.work` (Colima and Slack on top of a broad base; Colima is kept, commented until approved) and the `legacy-*` targets are replaced by the manifests above. The old files remain at commit `debe085e348bda5540ac1e51e15078b4f7a739a7`.

## Before the reset

`make check PROFILE=personal` lists installed packages that the manifests do not track. Software installed outside Homebrew does not appear; review `/Applications` and decide on each deliberately.

LockMyKeyboard is installed by `make personal` (not the core host profile) on macOS Tahoe or later. Its current cask installs an unsigned, non-notarized release and removes quarantine; review the source and checksum, explicitly trust the specific cask before installing, and grant Accessibility only when you choose to use it. On company Macs, obtain employer approval first. See [installation instructions](https://github.com/mahboobmonnamd/lock-my-keyboard).
