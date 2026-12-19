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

`brew/Brewfile.dev` restores what the earlier base gave a developer, chosen by frequent use, small footprint and no background service: `mise`, `uv` and `direnv`; the lint tools this repository's own checks use; small utilities; `lazydocker` and `dive`; `kubectl`, `kubecolor`, `kubectx`, `k9s`, `helm`, `kustomize`, `stern` and `kind`; the dotfiles' `k` and `lzd` aliases work again. The Docker CLIs come with the engine: OrbStack bundles them, and `Brewfile.work` lists them beside Colima, so no Mac carries two copies. Infrastructure as code is selected by profile: OpenTofu on personal Macs and employer-approved Terraform (BUSL-1.1) on work Macs.

These are still left out: host coding agents (commented lines only), extra container/VM engines (Podman machine, Rancher Desktop, vfkit), local models, Android Studio and the rarely used utilities. [Application decisions](applications.md) has the full list and the business-use check.

## Proposed composable development profiles

**Design for review, not implemented.** Development workload selection is separate
from machine policy and agent execution mode. Today the repository already has
Brewfiles for host, shell, dev, personal/work, Lima and UTM. However, the existing
`make bootstrap` includes terminal tools, `make dotfiles` installs the whole shell
bundle and links the default Stow set, and `make dev` installs the entire native
development bundle and runs `scripts/native_runtimes.sh install` for Rust, Node,
Go and Python. `make personal` includes a container engine, apps and infrastructure
tools; `make work` includes approved-policy infrastructure tooling. These are
useful existing workflows, not selective development profiles. `make check
PROFILE=personal|work` reports machine-wide Brewfile drift, not the selected
workload's missing dependencies.

### Workload catalogue (proposed)

All profiles inherit a minimal foundation: Apple Silicon prerequisites, Homebrew,
Git, Zsh and carefully selected terminal utilities. Separate common development
tools from editor/terminal preferences and configuration. No IDE, agent,
container engine or general-purpose VM is mandatory in the selective path.
The table describes capability requirements, not an approved inventory of new
software. Select existing tools first; add only verified gaps.

| Profile selector | Intended work and initial composition |
|---|---|
| `minimal` | Small foundation only; no language runtimes or GUI applications by default |
| `web` | Node via mise, project-managed TypeScript/package manager and browser tests |
| `backend` | Choose Go, Rust and/or Python language modules, HTTP/API tools and optional database clients; no database server by default |
| `fullstack` | Composition of web and backend plus selectable database tooling; container capability offered, not forced |
| `mobile` | Select iOS/macOS (Xcode), Android (SDK/Android Studio as appropriate) and/or Flutter; explicit SDK downloads, licence and device setup |
| `systems` | Rust via rustup, native C/C++ SDK/CLT, cmake, pkgconf, debugging and profiling; full Xcode only if required |
| `cloud` | Infrastructure as code and selected provider CLIs; preserve work/personal licensing and approval choices; no login or credential provisioning |
| `devops` | Kubernetes CLI, Helm and existing supporting tools, optional container client/engine and observability tools; no local cluster or service by default |
| `data` | Python via mise, uv and SQL clients; notebooks and data libraries managed per project |
| Custom selection | Combine profiles/modules and explicit local additions; no installer per profession |

Optional capabilities span all profiles: editor(s) including the existing Neovim
setup, AI coding, isolated Lima development, UTM desktop testing, and containers.
Keep AI tool installation separate from permissions, account enrollment and
runtime activation. A mobile or systems profile must not enable privileged UTM
automation; see [desktop VM qualification](desktop-vms.md#qualification-proposal-privileged-automated-testing).

### Composition and configuration contract

Prefer small reusable Homebrew Bundle manifests and a thin resolver in the existing
Makefile/scripts, not a language/package manager or one script per profession.
Use the existing Brewfiles as the starting point; split reusable entries when
necessary without changing the contents selected by legacy commands. In
particular, decouple runtime selection from the current all-language
`native_runtimes.sh` workflow before the new selective path calls it. Continue
using mise and rustup for project versions; do not override installed defaults,
trust an unreviewed project manifest or globally install project dependencies.

- Keep `PROFILE=personal|work` as the machine-policy axis; introduce a separate
  plural workload selector (`PROFILES` is proposed). Never infer work approval from
  profile selection. Resolve approved OpenTofu/Terraform and container choices
  explicitly; conflicting/unapproved choices fail before mutation. Do not implicitly
  activate both container engines, start VMs or expose credentials to agents.
- Resolve minimal + selected profiles + shared modules + explicitly selected
  capabilities and reviewed local additions to one deterministic union. Use
  Homebrew identity (entry kind, tap/qualified name, identifier and options) and
  resolve aliases; conflicting options or mutually exclusive runtimes/engines
  require a decision, not a silent last-writer-wins. Full stack expands its component
  profiles rather than duplicating a package list. Unknown names fail clearly.
- Local choices belong in the existing gitignored Brewfile/local configuration.
  Do not substitute a downloaded executable Brewfile or arbitrary shell code
  for a portable profile selection. Avoid committing account-specific identifiers,
  credentials and private overrides. Apply only explicitly selected Stow packages;
  preflight existing configs and preserve/backup with user consent. Keep themes,
  terminal preference, macOS defaults and personal apps independent.
- Preserve `make bootstrap`, `make dev`, `make dev-check`, `make personal`,
  `make work`, `make dotfiles`, `make check PROFILE=...`, `make vm`, `make utm`
  and explicit `make add` behavior. Do not silently reinterpret existing flags.
  A migration to a smaller selection must never uninstall software or disable
  security. No auto-starts, auto-login, remote access, licence acceptance, or
  automatic changes to account credentials.
- Use Homebrew and the existing provisioning scripts for install operations;
  no new service, profile database or dependency resolver for transitive packages.

### Candidate command interface

These are examples for design review, **not commands available in this revision**.

```sh
make profiles
make plan PROFILE=personal PROFILES="systems backend cloud" CAPABILITIES="ai lima"
make install PROFILE=personal PROFILES="systems backend cloud" CAPABILITIES="ai lima"
make check PROFILE=personal
```

The profile catalogue should show available modules and capabilities. Plan must be
read-only, including when Homebrew is missing: no brew update, download, install,
Stow operation, file overwrite, service start or automatic acceptance. Show
resolved packages and runtime defaults, already-present vs missing items,
manual SDK/licensing/policy steps, configuration changes/conflicts, estimated heavy
components and prerequisites. Do not promise installation sizes without data.
Install requires explicit invocation with the same reviewed choices; re-resolve
and stop on a changed security/policy or file conflict. A selective check command
can be added without changing the legacy drift check. Report incomplete/manual
steps instead of claiming a fully installed profile.

### Implementation order and validation

1. Qualify and integrate pending optimization/licensing changes before refactoring
   the installer. Re-audit actual main manifests and confirm licence/application
   policy. Review the profile vocabulary and compatibility contract.
2. Refactor shared manifests incrementally and specify the module/selection
   format. Implement deterministic read-only catalogue/plan and policy checking
   before any selective installer. No new tools merely to satisfy a profile name.
3. Add explicit selective installation, runtime and Stow selection and reporting
   of manual steps. Preserve current native, personal, work and contained-agent
   workflows. Keep existing guest provisioning independent from host selection.
4. Qualify fixture plans for minimal, each profile, fullstack composition, mixed
   profiles and custom additions (deduplication, unknown IDs, conflicts, refusal
   of unapproved caps, no writes in plan). On disposable Apple Silicon macOS,
   validate minimal has no unrelated installs; one runtime-only profile does not
   install others; work and personal policies remain distinct; a combined profile
   installs once and repeats safely; preexisting config/defaults survive; changing
   selection removes nothing; failed install is recoverable and retryable. Check
   legacy commands and their fixtures, and that existing Lima/UTM controls remain
   unchanged. Real mobile SDK/device and GUI cases require explicit live tests.
5. Publish onboarding and actual tested command examples, then solicit independent
   developer testing before promotion. Record test environment, exact revision,
   commands, observed outcomes and remaining gaps; no public profile claims
   based solely on this design or simulated fixtures.

Do not build an additional per-profile installer, add multiple VM engines,
or implement an automated guest privilege mode as part of profile selection.
