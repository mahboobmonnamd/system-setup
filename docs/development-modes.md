# ADR 002. Development modes: native for people, contained for agents

## Why this was revisited

ADR 001's objective is narrow: keep autonomous agents off the Mac user account. The first version of PR #13 went further. The bootstrap installed only Lima, the Kubernetes, container-client, runtime and utility tools were dropped, and the guest became the only documented place to develop. Three facts make that a poor default:

- Company Macs often prohibit local VMs. A guest is outside the company's endpoint protection and data-loss controls, so IT commonly blocks virtualization tools as restricted software or with an allowlist such as Santa. Where that applies, the old profile left a work laptop with no development path at all.
- The guest cannot do several kinds of work. Its firewall drops private ranges and allows only HTTPS, HTTP and Cloudflare DNS, so a VPN, internal DNS, private registries and SSH remotes are unreachable. It has no macOS SDK. (linux/amd64 was also missing then; the guest now runs it through Rosetta, which needs Rosetta installed on the Mac.)
- The human was never the threat being contained. Human tools that hold credentials (`kubectl`, `helm`, `docker`) are a risk only if an agent can use them. That is solved where the agent runs, not by removing them from the person.

## Decision

The Mac stays a full development machine for the person. Agents run in the most contained mode that the machine's policy allows.

| Mode | Install | Who works there | Use when |
|---|---|---|---|
| Native | `make bootstrap`, `make dotfiles`, `make dev`, and `make work` or `make personal` | The person | Always available. Xcode, VPN, corporate SSO and registries, Kubernetes; containers only where a container VM is allowed |
| Isolated | add `make vm`, then `./scripts/devctl up` | Agents with broad permissions | Local VMs are allowed and the work fits the guest (public network, Linux on arm64 or amd64 through Rosetta) |
| Sandboxed host | the agent's own sandbox, configured from `agents/` | Agents with approval prompts | VMs are unavailable or prohibited, the agent is approved, and the Mac holds nothing the agent must not read. Weaker than the others: see below |
| Remote | an employer devbox, Codespaces or a cloud agent | Agents and people | Corporate-network work, amd64 or heavy builds, repositories that must not share a trust domain |

The bootstrap no longer installs Lima. The isolated guest and its contract (ADR 001, `vm/SPEC.md`) are unchanged and remain the preferred place for an unattended agent.

## Choosing on a company laptop

Answer in order and stop at the first that settles it.

1. Does company policy allow coding agents at all, and with which accounts? If not, use native mode only.
2. Does the company provide a managed environment, such as a remote devbox, a cloud agent or managed Claude Code settings? Use it. Managed settings override the templates here.
3. Are local VMs allowed? Ask IT explicitly, not just whether Lima installs. Every container engine on macOS, Colima and Podman included, also runs a VM, so ask two separate questions: is a container engine approved, and is a general-purpose VM such as Lima approved? `make work` installs neither until you uncomment it.
   - Both allowed: use isolated mode for agents and the approved engine for containers.
   - Only a container engine: uncomment it in `Brewfile.work`; agents go to remote or sandboxed host mode.
   - Neither: no local containers or guest. Build images and run agents remotely, or sandboxed on the host under step 4.
4. Otherwise use the sandboxed host mode with an employer account, and only if the conditions under [Sandboxed host agents](#sandboxed-host-agents) hold.

## What each mode can do

| Workload | Native | Isolated guest | Sandboxed host agent | Remote |
|---|---|---|---|---|
| Xcode, signing, macOS UI tests | Yes | No | Builds possibly, if Xcode's caches are made writable. Never signing | macOS runners |
| VPN, internal DNS, private registries | Yes | No: blocked by design | Each new host is a prompt; TLS-intercepting proxies can break sandboxed tools | Depends on the environment |
| Containers | One Docker engine: OrbStack (personal) or Colima (work, once approved), with the Docker CLI, Compose and Buildx | Rootless Podman inside the guest, with the `docker` CLI and Compose | Not inside the sandbox. Run them yourself | Usually |
| linux/amd64 images | `docker buildx build --platform linux/amd64,linux/arm64` through Rosetta, on the default builder of OrbStack or of Colima started with `--vz-rosetta` | `podman build --platform ... --manifest` through Rosetta | Through you | Native amd64 runners, and programs that need x86 instructions Rosetta lacks |
| Kubernetes, Terraform, cloud CLIs | Yes, with your credentials | None enrolled | Credential paths are denied | Per company policy |

OrbStack and Colima set their own memory limit. A newly created guest on a 24 GiB Mac defaults to 12 GiB; use `devctl sizing` to check the actual allocation and reserve RAM for both the Mac and any separate container engine.

## Desktop OS tests (optional)

For human-operated graphical OS compatibility testing, `make utm` installs a separate desktop hypervisor. See [desktop VM profiles](desktop-vms.md). It is not the managed agent guest and does not inherit its isolation contract. Use it only when company policy allows it.

## Sandboxed host agents

Use this mode only when the isolated guest is not available. **It does not give the guest's confidentiality.** The agent runs as you, the vendors say their sandboxes reduce risk but are not a complete isolation boundary, and anything a sandboxed command can read can leave through any domain you approve.

Use it only when all of these hold:

- The employer approves the agent, the account and this mode, or ships its own managed settings, which then take precedence.
- Nothing on the Mac is more sensitive than the repository itself. A personal Mac with your own keys, browser profiles and documents, or a work Mac with other customers' data, fails this. Use the guest or a remote environment instead.
- You are present to answer prompts. No unattended runs in this mode.

| | Claude Code template | Codex template |
|---|---|---|
| Writes | Working directory only | Workspace only |
| Reads by commands | Everything except the denied credential paths | Almost everything, including `~/.ssh` |
| Reads by file tools | Working directories only | No separate control |
| Network | Each domain is a prompt | Off; each escalation is a prompt |

These rows describe the vendors' documented behaviour. On 2026-12-04, one-off checks on one Mac agreed: Claude Code 2.1.311 refused a read and a write outside the working directory and an unlisted domain, and `codex sandbox` (0.170.0) blocked an outside write and HTTPS but read `~/.ssh/config`. A full Codex session was not tested. Neither check is repeated automatically, so confirm the behaviour you depend on after an upgrade.

Because Codex's sandbox does not restrict reads, treat any network approval in Codex host mode as permission to send your home directory. Prefer the Claude Code template, the guest or a remote environment when credentials are present. No company's policy was consulted; the questions above are what to put to IT.

- Claude Code: run `make agent-sandbox` (or merge `agents/claude-settings.json` into `~/.claude/settings.json` by hand; the target backs up the old file first). It turns on the macOS Seatbelt sandbox and refuses to start without it (`failIfUnavailable`). It removes the unsandboxed retry, disables `--dangerously-skip-permissions`, limits file tools to the working directories, and denies the credential paths and token variables used by the `make dev` tools, plus the VM keys and engine sockets under `~/.colima`, `~/.orbstack`, `~/.lima` and `~/.devbox`. Network access starts empty, so each new domain is a prompt. [Sandboxing](https://code.claude.com/docs/en/sandboxing) · [settings](https://code.claude.com/docs/en/settings-reference)
- Codex: merge `agents/codex-config.toml` into `~/.codex/config.toml`. It sets `workspace-write` with `on-request` approval, no network, and only core environment variables. Seatbelt still lets Codex read most of your home directory, so the network prompt is the control that matters: never approve broad network access in this mode. [Sandboxing](https://developers.openai.com/codex/concepts/sandboxing) · [configuration](https://developers.openai.com/codex/config-reference)
- Never add `docker`, `kubectl`, `helm`, `tofu`, `gh` or a shell to Claude Code's `excludedCommands`, and never allow the Docker socket. Each one hands the agent your full access.
- Never use the broad-permission flags from the guest workflow on the host.

## Disk use in native mode

Only the guest has a disk limit. Native work grows the Mac's own volume, so reclaim it deliberately. Everything in the first table is regenerable, costing a rebuild or a download, except data a row names: cluster and machine volumes.

| What grows | Inspect | Reclaim |
|---|---|---|
| Homebrew downloads and old versions | `du -sh ~/Library/Caches/Homebrew` | `brew cleanup --prune=all` |
| Xcode build output | `du -sh ~/Library/Developer/Xcode/DerivedData` | delete that folder with Xcode closed |
| Simulators for removed runtimes | `xcrun simctl list devices unavailable` | `xcrun simctl delete unavailable` |
| Unused runtime versions | `mise ls` | `mise prune` |
| Python package cache | `uv cache dir` | `uv cache prune` |
| Container images and build cache | `docker system df` | `docker builder prune`, then `docker image prune`; add `--volumes` only after checking what the volumes hold |
| Local Kubernetes clusters | `kind get clusters` | `kind delete cluster --name NAME`, which also deletes the cluster's persistent volumes |
| Simulator runtimes for old iOS versions | `xcrun simctl runtime list` | `xcrun simctl runtime delete ID` |
| The Colima or OrbStack disk | `colima list`, OrbStack settings | prune inside it first; deleting the machine also deletes its volumes |

These hold work, so never clear them by size, age or folder name:

- Git worktrees made by agent apps, such as `~/.codex/worktrees` and `.claude/worktrees` inside projects. Each can carry commits, stashes or files that exist nowhere else. In each one check `git status` and `git log --branches --not --remotes`, then remove it through the app or with `git worktree remove`.
- Container volumes, Xcode Archives (they hold the symbols for shipped builds), and anything under `~/Developer`.
- The guest under `~/.devbox`. Use `./scripts/devctl status`; never delete its files by hand. Use `devctl sizing` to check the primary disk cap. Space freed inside the guest is not necessarily handed back to the Mac.

## Tools kept for people

`make dev` now also installs missing native runtime defaults (Rustup stable with Cargo, Clippy and Rustfmt; mise Node 24, stable Go and Python 3.13), preserving existing defaults. `make dev-check` builds and runs local smoke programs. No VM or guest is started. Project-specific toolchain versions and native libraries remain project responsibilities.

`brew/Brewfile.dev` restores what the earlier base gave a developer, chosen by frequent use, small footprint and no background service: `mise` and `uv` (optional Mac `direnv` for .envrc projects); the lint tools this repository's own checks use; small utilities; `lazydocker` and `dive`; `kubectl`, `kubecolor`, `kubectx`, `k9s`, `helm`, `kustomize`, `stern` and `kind`; the dotfiles' `k` and `lzd` aliases work again. The Docker CLIs come with the engine: OrbStack bundles them, and `Brewfile.work` lists them beside Colima, so no Mac carries two copies. Infrastructure as code is selected by profile: OpenTofu on personal Macs and employer-approved Terraform (BUSL-1.1) on work Macs.

These are still left out: host coding agents (commented lines only), extra container/VM engines (Podman machine, Rancher Desktop, vfkit), local models, Android Studio and the rarely used utilities. [Application decisions](applications.md) has the full list and the business-use check.
