# Application decisions

Default rule: the Mac holds a hypervisor, a terminal and what a person operates by hand. Anything that executes project code or runs an autonomous agent belongs in the guest. Nothing here uninstalls software from an existing Mac; it only changes what a fresh install brings back.

## Which manifest goes on which Mac

| Manifest | Personal Mac | Company laptop | Contents |
|---|---|---|---|
| `Brewfile.host` | `make bootstrap` | `make bootstrap` | lima, herdr, cmux |
| `Brewfile.shell` | `make dotfiles` | `make dotfiles` | terminal tools used by the dotfiles, Ghostty, one font |
| `Brewfile.personal` | `make personal` | never | bitwarden, brave-browser, obsidian, orbstack, age, sops, restic, rclone; others commented |
| `Brewfile.work` | never | `make work` | podman, podman-desktop; others commented until approved |
| `Brewfile.local` | with `make dotfiles` | with `make dotfiles` | private, untracked additions for that Mac |

`make check PROFILE=work` or `PROFILE=personal` lists installed packages that the chosen machine's manifests do not track.

## Business-use check, December 2026

This records what vendors' licences and terms said when read. It is not legal advice and it is not your employer's approval: company IT policy applies on top, including whether a local VM and autonomous agents are allowed at all. Check again before relying on it. The personal Mac is not constrained by this table.

| Software | Business use | Condition | Company laptop | Source |
|---|---|---|---|---|
| Lima | Free | Apache-2.0 | host bundle | [licence](https://github.com/lima-vm/lima/blob/master/LICENSE) |
| Herdr | Free | Apache-2.0 from v0.8.0; earlier versions differed | host bundle | [licence](https://github.com/herdrdev/herdr/blob/master/LICENSE) |
| cmux | Free app | GPL-3.0-or-later; its server directories are BUSL-1.1 and need a commercial licence to self-host | host bundle | [licence](https://github.com/manaflow-ai/cmux/blob/main/LICENSE), [terms](https://cmux.com/terms-of-service) |
| Shell bundle tools, Ghostty | Free | Open-source licences reported by Homebrew or the repository | shell bundle | `brew info` |
| JetBrains Mono Nerd Font | Free | SIL OFL for the font; bundled icon sets were not audited | shell bundle | [licence](https://github.com/JetBrains/JetBrainsMono/blob/master/OFL.txt) |
| Podman, Podman Desktop | Free | Apache-2.0 (Podman also includes GPL parts) | installed | [licence](https://github.com/podman-desktop/podman-desktop/blob/main/LICENSE) |
| Rancher Desktop | Free | Apache-2.0 | commented alternative | [licence](https://github.com/rancher-sandbox/rancher-desktop/blob/main/LICENSE) |
| OrbStack | **Paid for commercial use** | The free tier follows the use, not the owner of the Mac: freelance, client or employer work needs a licence even on a personal machine. The pages also mention a US$10,000 yearly earnings threshold; do not read it as an exemption without checking the terms | excluded | [licensing](https://docs.orbstack.dev/licensing), [terms](https://docs.orbstack.dev/legal/terms) |
| Docker Desktop | Paid for many employers | Free commercially only under both 250 employees and US$10M revenue; government pays | excluded | [licence](https://docs.docker.com/subscription/desktop-license/) |
| Tailscale | **Paid for commercial use** | Personal plan is non-commercial | excluded | [pricing](https://tailscale.com/pricing) |
| Obsidian | Free | Commercial licence now optional | commented | [licence](https://obsidian.md/license) |
| Google Chrome | Free | Google terms | commented | [enterprise](https://chromeenterprise.google/browser/download/) |
| Visual Studio Code | Free | Microsoft build licence allows commercial use; extensions differ | commented | [FAQ](https://code.visualstudio.com/docs/supporting/faq) |
| Bitwarden | Allowed with conditions | Free or paid account, subject to terms; work secrets in a personal vault is a policy question | commented | [FAQ](https://bitwarden.com/help/billing-faqs/) |
| Loop, Finicky | Free | GPL-3.0, MIT | commented | [Loop](https://github.com/MrKai77/Loop/blob/develop/LICENSE), [Finicky](https://github.com/johnste/finicky/blob/main/LICENSE) |
| Brave | Apparently allowed | The terms grant a "personal, non-exclusive" licence with no non-commercial limit found, and Brave documents organisation-managed group policy and MDM deployment. No express business permission or support contract was found. The Group Policy article refused automated reading and was seen only in search excerpts | commented | [terms](https://brave.com/terms-of-use/), [group policy](https://support.brave.app/hc/en-us/articles/360039248271-Group-Policy) |
| Discord | Unclear | Licence is worded "personal"; no ban or permission found | excluded | [terms](https://discord.com/terms) |
| Google Drive, personal account | Unclear | Keep company data in an employer-managed account | excluded | [terms](https://policies.google.com/terms) |
| Slack | Not checked | Use the employer's workspace | commented | |
| age, sops, restic, rclone | Free | Open source; listed as personal because they serve the personal infrastructure role | add if needed | `brew info` |

## Agent accounts for work

The guest installs the same Claude Code and Codex binaries on either Mac; which account you sign in with decides the terms.

- Claude Code: use an employer-provided Team, Enterprise or API account, which falls under [commercial terms](https://www.anthropic.com/legal/commercial-terms). Free, Pro and Max fall under [consumer terms](https://www.anthropic.com/legal/consumer-terms), where model training is a user setting. Consumer terms differ by region; read the version that applies to you before using one for work.
- Codex: the CLI is Apache-2.0. Use an employer-provided Business, Enterprise or API account. Individual ChatGPT plans [may train on content](https://openai.com/policies/how-your-data-is-used-to-improve-model-performance/) unless turned off.
- Never sign personal accounts into a work guest, or company accounts into the personal one.

## Dropped from the earlier base, personal and work manifests

| Entries | Reason | If needed again |
|---|---|---|
| antigravity, antigravity-cli, opencode, opencode-desktop, openclaw, terax, warp, cursor | Overlap with Claude Code, Codex, cmux and Herdr. A host agent can read everything the signed-in user can. | Run a command line agent in the guest after review. |
| claude, claude-code, codex, chatgpt | Agents moved to the guest, pinned by digest. Desktop chat is available in the browser. | A desktop client used purely for chat can be added to `Brewfile.local`; do not use its local code or file features. |
| beads, llmfit, github-mcp-server, ollama-app | Agent helpers and local models with no current host role. Models consume tens of GiB. | Guest, or a dedicated model host. |
| android-studio, cocoapods, ruby, lua, liblinear, mise, rustup, uv, zig, cmake, ninja, pkgconf, golangci-lint | Language runtimes and SDKs execute project code and grow unbounded caches. | Project toolchain or container in the guest. Xcode from the App Store only for a native requirement. |
| docker, docker-compose, docker-buildx, colima, vfkit, utm, lazydocker, dive | Several container and VM engines with separate disk images. | Rootless Podman in the guest; OrbStack (`make personal`) or Podman (`make work`). |
| kubernetes-cli, kubectx, kubecolor, k9s, helm, kind, stern, kustomize, krew, hashicorp/tap/terraform | Infrastructure administration with powerful credentials. OrbStack bundles kubectl on the personal Mac. | `Brewfile.local` on an operator machine. |
| tmux, sesh | Herdr covers multiplexing; the tmux config stays in `stow/tmux`. | `brew install tmux sesh`, then `make stow PACKAGES=tmux`. |
| shellcheck, shfmt, yamllint, markdownlint-cli2, pre-commit, just, hyperfine, watchexec, tokei, git-absorb, difftastic, fx, glow, xh, yq, sd, dust, duf, btop, procs, gping, tlrc, watch, wget, direnv, htop, fish, nmap | Convenience or project tooling. | `make add NAME=... TO=shell` for ones you use. |
| google-chrome, google-drive, discord, visual-studio-code, loop, finicky | Second browser, sync and messaging clients, window and URL helpers. | Commented lines in the machine manifests. |
| appcleaner, ngrok, raspberry-pi-imager, browserino, lock-my-keyboard | Occasional utilities; ngrok publishes local services. | Install when the task arises. |
| slack | Follows the employer's workspace. | Commented line in `Brewfile.work`. |

`direnv`, `mise` and similar shell hooks now activate only when the tool is present. The Neovim Claude integration was removed.

## Earlier work profile

The previous `Brewfile.work` (Colima and Slack on top of a broad base) and the `legacy-*` targets are replaced by the manifests above. The old files remain at commit `debe085e348bda5540ac1e51e15078b4f7a739a7`.

## Before the reset

`make check PROFILE=personal` lists installed packages that the manifests do not track. Software installed outside Homebrew does not appear; review `/Applications` and decide on each deliberately.
