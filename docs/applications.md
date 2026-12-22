# Application decisions

Default rule: the Mac is a full development machine for the person. Autonomous agents run in the most contained mode the machine allows, chosen in [development modes](development-modes.md). Nothing here uninstalls software from an existing Mac; it only changes what a fresh install brings back.

## Which software goes on which Mac

`brew/profiles.json` is the only catalogue. [What each setup installs](https://mahboobmonnamd.github.io/system-setup/mac-setup/profile-contents/) lists it for Personal, Work, Minimal and every profile; Personal and Work differ in the machine-specific entries (Seyal, Brave, Bitwarden, OpenTofu or Terraform, OrbStack or Colima), and anything needing employer approval is gated on Work. Nothing here uninstalls software.

## Business-use check, December 2026

This records what vendors' licences and terms said when read. It is not legal advice and it is not your employer's approval: company IT policy applies on top, including whether a local VM and autonomous agents are allowed at all. Check again before relying on it. The personal Mac is not constrained by this table.

| Software | Business use | Condition | Company laptop | Source |
|---|---|---|---|---|
| Lima | Free | Apache-2.0 | Lima tool, only if VMs are allowed | [licence](https://github.com/lima-vm/lima/blob/master/LICENSE) |
| Herdr | Free | Apache-2.0 from v0.8.0; earlier versions differed | Lima guest only | [licence](https://github.com/herdrdev/herdr/blob/master/LICENSE) |
| Shell bundle tools | Free | Open-source licences reported by Homebrew or the repository | shell bundle | `brew info` |
| Developer CLI tools | Free | Open-source licences reported by Homebrew | language and infrastructure profiles | `brew info` |
| Colima; Docker CLI, Compose and Buildx | Free | MIT; the Docker clients are Apache-2.0 and need no Docker Desktop subscription. Colima runs a Lima VM, so it needs the same approval as Lima | optional tool, approval needed | [licence](https://github.com/abiosoft/colima/blob/main/LICENSE) |
| OpenTofu | Free | MPL-2.0 | Personal infrastructure tool | [licence](https://github.com/opentofu/opentofu/blob/main/LICENSE) |
| Terraform | Allowed with conditions | BUSL-1.1: internal use is permitted, offering a competing hosted product is not; not open source | work profile; confirm employer approval | [licence](https://github.com/hashicorp/terraform/blob/main/LICENSE) |
| JetBrains Mono Nerd Font | Free | SIL OFL for the font; bundled icon sets were not audited | shell bundle | [licence](https://github.com/JetBrains/JetBrainsMono/blob/master/OFL.txt) |
| OrbStack | **Paid for commercial use** | The free tier follows the use, not the owner of the Mac: freelance, client or employer work needs a licence even on a personal machine. The pages also mention a US$10,000 yearly earnings threshold; do not read it as an exemption without checking the terms | not offered | [licensing](https://docs.orbstack.dev/licensing), [terms](https://docs.orbstack.dev/legal/terms) |
| Docker Desktop | Paid for many employers | Free commercially only under both 250 employees and US$10M revenue; government pays | not offered | [licence](https://docs.docker.com/subscription/desktop-license/) |
| Tailscale | **Paid for commercial use** | Personal plan is non-commercial | not offered | [pricing](https://tailscale.com/pricing) |
| Obsidian | Free | Commercial licence now optional. Core plugins only; a work vault belongs on employer-approved storage | optional tool | [licence](https://obsidian.md/license) |
| Google Chrome | Free | Google terms | Personal default; approval needed on a work Mac | [enterprise](https://chromeenterprise.google/browser/download/) |
| Visual Studio Code | Free | Microsoft build licence allows commercial use; extensions differ | Visual Studio Code tool; confirm employer approval | [FAQ](https://code.visualstudio.com/docs/supporting/faq) |
| Bitwarden | Allowed with conditions | Free or paid account, subject to terms; work secrets in a personal vault is a policy question | optional tool, approval needed | [FAQ](https://bitwarden.com/help/billing-faqs/) |
| Loop, Finicky | Free | GPL-3.0, MIT | Optional tools; Loop and Finicky need approval on a work Mac | [Loop](https://github.com/MrKai77/Loop/blob/develop/LICENSE), [Finicky](https://github.com/johnste/finicky/blob/main/LICENSE) |
| AI video tools (FFmpeg, yt-dlp, whisper.cpp, HyperFrames, Kokoro) | Free | Open-source tools; setup also downloads the Parakeet model and installs agent skills (see docs/ai-video.md) | AI video profile; approval needed on a work Mac | [HyperFrames](https://github.com/heygen-com/hyperframes) |
| Brave | Apparently allowed | The terms grant a "personal, non-exclusive" licence with no non-commercial limit found, and Brave documents organisation-managed group policy and MDM deployment. No express business permission or support contract was found. The Group Policy article refused automated reading and was seen only in search excerpts | optional tool, approval needed | [terms](https://brave.com/terms-of-use/), [group policy](https://support.brave.app/hc/en-us/articles/360039248271-Group-Policy) |
| Discord | Unclear | Licence is worded "personal"; no ban or permission found | Personal default; approval needed on a work Mac | [terms](https://discord.com/terms) |
| Google Drive, personal account | Unclear | Keep company data in an employer-managed account | Personal default; approval needed on a work Mac | [terms](https://policies.google.com/terms) |
| Slack | Not checked | Use the employer's workspace | not offered | |
| age, sops, restic, rclone | Free | Open source; the backup tool; not needed for work | optional tool | `brew info` |

## Agent accounts for work

The guest installs the same Claude Code and Codex binaries on either Mac; which account you sign in with decides the terms.

- Claude Code: use an employer-provided Team, Enterprise or API account, which falls under [commercial terms](https://www.anthropic.com/legal/commercial-terms). Free, Pro and Max fall under [consumer terms](https://www.anthropic.com/legal/consumer-terms), where model training is a user setting. Consumer terms differ by region; read the version that applies to you before using one for work.
- Codex: the CLI is Apache-2.0. Use an employer-provided Business, Enterprise or API account. Individual ChatGPT plans [may train on content](https://openai.com/policies/how-your-data-is-used-to-improve-model-performance/) unless turned off.
- Never sign personal accounts into a work guest, or company accounts into the personal one.

## Left out of the catalogue

| Entries | Reason | If needed again |
|---|---|---|
| antigravity, antigravity-cli, opencode, opencode-desktop, openclaw, terax, warp, cursor | Overlap with Claude Code and Codex. A host agent can read everything the signed-in user can. | Run a command line agent in the guest after review. |
| claude-code, codex (host CLIs) | Personal defaults (owner's choice); approval needed on a work Mac; the guest has pinned copies. | Select them after applying the `agents/` sandbox settings. The `codex-app` desktop cask is discontinued; its replacement is the `chatgpt` cask, an optional app. |
| beads, llmfit, github-mcp-server, ollama-app | Agent helpers and local models with no current host role. Models consume tens of GiB. | Guest, or a dedicated model host. |
| android-studio, cocoapods, ruby, lua, liblinear, rustup, zig, cmake, ninja, pkgconf, golangci-lint | SDKs and toolchains with large caches; `mise` installs most per project. | `mise use`. Xcode from the App Store for native work. |
| vfkit | Extra VM engine. | Colima (Work) or OrbStack (Personal) through the container engine tool. |
| UTM | Restored only as an optional desktop OS testing tool, not a container or agent engine. | [Desktop VM testing](desktop-vms.md). Guest OS licences are separate. |
| podman, podman-desktop | A second engine family beside Docker; on the Mac it needs a Docker compatibility socket and its own VM tool | Colima, which reuses Lima and runs the Docker engine itself |
| rancher | An Electron app with k3s, heavier than Colima for the same Docker engine | Colima, or `kind` for a cluster |
| docker, docker-compose, docker-buildx alongside OrbStack | OrbStack bundles its own copies; with them a personal Mac had two of each | Installed only beside Colima on Work |
| krew | Plugin manager that downloads unreviewed binaries. | `brew install krew` yourself. |
| ghostty | Optional standalone terminal; not part of the managed setup | Install separately only if you choose to use it |
| claudecode.nvim (LazyVim extra) | It cannot reach the agent in the guest, and in host mode its editor tools run outside the agent's command sandbox | `:LazyExtras`, `ai.claudecode`, in sandboxed host mode |
| vim-herdr-navigation (`Ctrl-h/j/k/l` across Herdr and Neovim) | Herdr runs only in the guest and uses its default navigation keys | `Ctrl-b h/j/k/l` |
| pane-numbers Herdr plugin | Dead in the guest for the same reason, and its key is Herdr's default detach | `Ctrl-b h/j/k/l`, `Ctrl-b Tab` or the mouse |
| tokei, fx, glow, duf, procs, gping, watch, htop, fish, nmap | Rarely used, or duplicated by a kept tool. | `brew install` it yourself. |
| google-chrome, google-drive, discord, finicky | Second browser, sync and messaging clients, window and URL helpers. | Commented lines in the machine manifests. |
| appcleaner, ngrok, raspberry-pi-imager, browserino | Occasional utilities; ngrok publishes local services. | Install when the task arises. |
| slack | Follows the employer's workspace. | Install it yourself. |

`mise` and similar shell hooks activate only when the tool is present. On macOS, install `direnv` for projects that require .envrc, and Yazi only if you want a file manager. Zsh plugins come from Homebrew; fzf-git.sh is pinned and checksum-verified during `make setup` or `make configure`. No Zinit is needed. Lima provisioning is unchanged.

Included in the language, Kubernetes and utility tools after review: mise, uv, shellcheck, shfmt, pre-commit, yamllint, markdownlint-cli2, just, yq, sd, dust, btop, tlrc, wget, watchexec, hyperfine, difftastic, xh, git-absorb, lazydocker, dive, kubernetes-cli, kubecolor, kubectx, k9s, helm, kustomize, stern, kind, and profile-specific infrastructure tooling (OpenTofu for personal, Terraform for work). They are human-operated and hold your credentials; [development modes](development-modes.md) says how agents are kept away from them.

## Terminal and editor shortcuts

Shortcuts are the tools' defaults, so built-in help and upstream documentation match the machine. The earlier tmux-style Herdr keys, Herdr key remaps and the Neovim `jk` and `<Space>w` mappings are gone; `<Space>w` hid LazyVim's window menu. The one addition is Herdr's scratch terminal on `Ctrl-b t`. Resizing moved from `prefix+H/J/K/L` to resize mode (`Ctrl-b r`). Opt-in tmux now uses its default `Ctrl-b` prefix.

## Knowledge management

Choice: Obsidian over a folder of plain Markdown, with core plugins only (daily notes, templates, properties and Bases for tables of projects, decisions, delegations, commitments and risks) and Restricted mode on. The files stay readable by any editor or agent. Community plugins stay off: they run code, and [a 2026 campaign](https://www.elastic.co/security-labs/phantom-in-the-vault) used plugin sync from a shared vault to run commands.

Logseq was not chosen: its Markdown edition now receives only security and dependency fixes, and the main edition stores a database whose Markdown export loses properties ([announcement](https://logseq.io/p/e3YDyX5AYr)). Cloud-first tools keep the data with the vendor.

Notes about people, performance and risks at work are the employer's data: keep them in a separate vault on approved storage, use only an employer-approved AI account on it, and do not back it up to a personal account. The workspace design itself (structure, note types, templates, views, review rhythm, retention and AI workflow) is a separate piece of work.

## Before the reset

Software installed outside Homebrew does not appear; review `/Applications` and decide on each deliberately.

LockMyKeyboard is an optional tool on macOS Tahoe or later. Its current cask installs an unsigned, non-notarized release and removes quarantine; review the source and checksum, explicitly trust the specific cask before installing, and grant Accessibility only when you choose to use it. On company Macs, obtain employer approval first. See [installation instructions](https://github.com/mahboobmonnamd/lock-my-keyboard).
