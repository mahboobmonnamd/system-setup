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

The legacy dev bundle still leaves out host coding agents (commented lines only), extra container/VM engines (Podman machine, Rancher Desktop, vfkit), local models, Android Studio and the rarely used utilities. [Application decisions](applications.md) has the full list and the business-use check.

## Selective development profiles

Start from the developer persona, not the hardware or an inventory of apps.
The original targets (`bootstrap`, `dotfiles`, `dev`, `personal`, `work`,
`vm`, `utm`, and `check`) remain available. The new path does not invoke
the broad legacy installers or link their configuration.

| Persona | Additional default tools or decisions |
|---|---|
| `developer` (default) | Terminal, editor, Git/GitHub, fuzzy search, diff/navigation, prompt, history, completion and secret-scanning tools |
| `web` — frontend developer | Node through mise; project-managed TypeScript and browser tooling |
| `backend` — backend developer | Python through mise, uv, HTTP client, just, PostgreSQL client |
| `fullstack` — full-stack developer | Web and backend: Node, Python, HTTP and PostgreSQL clients |
| `mobile` — mobile developer | Android Studio, Flutter and manual Xcode/Simulator setup |
| `systems` — systems engineer | Rustup, CLT/C/C++, cmake, pkgconf, hyperfine |
| `cloud` — cloud architect | OpenTofu on personal Macs, approved Terraform on work Macs; AWS CLI and YAML tools |
| `devops` — DevOps/SRE | Kubernetes CLI, Helm, Kustomize, kubectx, k9s, stern, YAML and shell quality tools |
| `data` — data engineer | Python through mise, uv, DuckDB; notebook packages per project |

Every developer persona inherits the general developer foundation: Apple Silicon
prerequisites and Homebrew; Git, gh, delta, lazygit, gitleaks, jq, ripgrep, fzf,
fd, bat, eza, zoxide, Stow; the tuned Zsh completion, autosuggestions, alias
reminders, highlighting, fzf-tab, Starship, Atuin and JetBrains Mono Nerd Font;
a terminal and editor. Seyal is the recommended
personal terminal, Neovim the default editor. Work Macs default to their existing
terminal so the third-party trusted cask is not silently approved. Existing
tools remain a valid choice:

| Choice | Options |
|---|---|
| `DEV_TERMINAL` | `auto` (personal Seyal, work existing), `seyal`, `existing` |
| `DEV_EDITOR` | `auto` (Neovim), `neovim`, `vscode`, `existing` |

These choices select software, not system-wide default application handlers.
Switching selection does not remove previous software. Configuration is
reviewed and linked separately, with a recommended command printed by the
plan. No personal configuration is overwritten during package installation.

Combinations deduplicate packages and runtime requests; fullstack expands web
and backend rather than repeating their lists. Each persona is useful without
choosing any additional capability. Advanced users can replace a recommended
group with their own explicit selection:

| Group | Default | Override with `CAPABILITIES` |
|---|---|---|
| Backend language | Python | `node`, `go`, `rust`, `python` |
| Mobile platforms | iOS, Android, Flutter | `ios`, `android`, `flutter` |
| Cloud provider | AWS | `aws`, `azure`, `gcp` |

Only an explicit selection in the corresponding group replaces its default;
other capabilities add tools. Composed personas retain their required tools
(for example, fullstack still includes Node when the backend uses Go).
Python and AWS are recommendations, not claims that they fit every project.
Mobile SDKs require significant disk space; choose a single platform only
when that is your actual workload. iOS uses manual Xcode installation, and
Flutter needs the relevant native SDK for mobile builds. PostgreSQL tools
come from Homebrew's keg-only [libpq](https://formulae.brew.sh/formula/libpq);
the curated Zsh config adds its bin directory, otherwise use
`"$(brew --prefix libpq)/bin/psql" --version`. No database server is started.

Other optional capabilities include database analytics clients, backup utilities,
AI CLI agents, containers, Lima and UTM. No persona implicitly starts an agent,
container engine, VM or cluster. See official Homebrew entries for
[Android Studio](https://formulae.brew.sh/cask/android-studio),
[Flutter](https://formulae.brew.sh/cask/flutter), [DuckDB](https://formulae.brew.sh/formula/duckdb),
[AWS CLI](https://formulae.brew.sh/formula/awscli), [Azure CLI](https://formulae.brew.sh/cask/azure-cli)
and [Google Cloud CLI](https://formulae.brew.sh/cask/gcloud-cli). Confirm vendor
terms and employer approval before installing any work tooling.

### General developer onboarding

Start with Apple Silicon Command Line Tools (`xcode-select --install`) and
clone the repository as the intended non-root account. On multi-user Macs,
install through the authorized account that owns the native Homebrew prefix;
other accounts can use its installed tools according to local policy. Do not
run Homebrew as root or automatically change prefix ownership. In the checkout:

```sh
make profiles
make setup
eval "$(/opt/homebrew/bin/brew shellenv)"
make verify
```

`make setup` combines the steps below: choose profiles, foundation parts and
optional tools, review the complete plan, then install, configure and (only
with your consent) apply macOS preferences. The choices are remembered in
`~/.config/system-setup/selection.json`. The individual steps remain
available and read the same selection: `make plan`, `make install` (packages
and runtimes), `make configure` (curated configuration only, also for tools
you installed yourself) and `make verify`. Variables given on the command
line override the remembered values; `ADD='aws mobile'` extends it,
`FRESH=1` ignores it and `none` clears a list (`SKIP=none`).

The default `PROFILES=developer` is the foundation: Seyal (personal Macs),
Mise, Neovim, curated Zsh, Git/SSH configuration and macOS preferences, and
no language runtime. Specialized profiles add Node/Go/Python (Mise) or Rust
(Rustup). Profiles can be combined and never limit individual choices.
`PROFILES=minimal` stays small, with only Git, GNU Stow, jq, ripgrep and the
Git/SSH configuration.

On macOS the Zsh files and fzf-git helper are configured only if the actual
login shell is Zsh; a different or unverifiable shell is preserved. Stow never
replaces existing files: a conflict stops only that package (and those that
need it) and is listed. Keep local Git settings in `~/.gitconfig.local`.
The macOS preview and settings apply remain explicit, because they modify
personal preferences. Review Neovim's configuration before launching it;
LazyVim bootstraps its plugins separately.

### Developer persona examples

```sh
# Default recommendations: no individual tools to pick.
make plan PROFILE=personal PROFILES=web
make plan PROFILE=personal PROFILES=backend
make plan PROFILE=personal PROFILES=fullstack
make plan PROFILE=personal PROFILES=mobile
make plan PROFILE=personal PROFILES="systems cloud"
make plan PROFILE=work PROFILES=devops

# Advanced exceptions, not required for normal setup.
make plan PROFILE=personal PROFILES=backend CAPABILITIES=go
make plan PROFILE=personal PROFILES=mobile CAPABILITIES="ios flutter"
make plan PROFILE=personal PROFILES=cloud CAPABILITIES=gcp
make plan PROFILE=personal PROFILES=fullstack CAPABILITIES=containers
make plan PROFILE=work PROFILES=devops CAPABILITIES=containers
```

For the last example, review IT policy first. Only after approval may you
repeat the selection with `WORK_APPROVED=1` and explicitly install. The work
container engine is Colima with Docker clients; launching Colima, linking
Compose/Buildx plugins, credentials and contexts are manual. Work VM, host
agent, explicitly selected Seyal and infrastructure-as-code capabilities require
the same explicit acknowledgement. Do not treat a command flag as employer
approval. Personal container choice is OrbStack, not Colima. Seyal uses the
same explicitly trusted project cask as legacy bootstrap; review its source
and keep system Gatekeeper enabled.

### Skip exceptions to the curated toolset

For example, a full-stack developer who already uses another history tool
and does not need PostgreSQL clients:

```sh
make plan PROFILE=personal PROFILES=fullstack SKIP="atuin libpq"
make install PROFILE=personal PROFILES=fullstack SKIP="atuin libpq"
make check-profile PROFILE=personal PROFILES=fullstack SKIP="atuin libpq"
```

- `SKIP` accepts space-separated reviewed module or capability IDs (e.g.
  `python`, `ios`, `iac`, `ai`) and unambiguous package names
  (`atuin`, `android-studio`) or exact plan identities (`brew:uv`,
  `cask:android-studio`). Module IDs take precedence; use exact package
  identities for package-only omission. `make profiles` lists module IDs.
  Known but unselected entries are no-ops; unknown/ambiguous entries fail
  before install. Exclusions win over inherited and explicit selections.
- Mise remains the runtime manager for Node, Go and Python; Rustup for Rust.
  Skip a language to omit that language and its module. A shared manager stays
  if another selected language needs it. `SKIP=mise` omits mise and all
  selected mise-managed runtime provisioning; `SKIP=rustup` omits Rust
  provisioning. A skipped manager will not be invoked even if installed.
- The plan lists the configuration it will link. Each configuration needs its
  tool: skipping delta omits the delta pager configuration and the
  delta-dependent LazyGit one, while Git/SSH configuration needs no developer
  tools. `SKIP=config:nvim` excludes one configuration, `CONFIGS=lazygit` adds
  one (with its tools), and `SKIP=macos` or `SKIP=fzf-git` omit those steps.
  Skipping packages does not deactivate existing plugins, change configuration
  or remove any software.
- This filters top-level requests only; Homebrew may still install a skipped
  package as a dependency. Command Line Tools/Homebrew prerequisites are not
  package selections. Legacy targets (`make dev`, `make personal`,
  `make work`, `make dotfiles`, etc.) retain their independent workflows
  and reject a nonempty `SKIP` rather than silently ignoring it. Use the
  selective plan/install/check targets.
- For optional curated Dock pinning, repeat the same selectors with
  `make macos-plan CURATED_DOCK=1 ...`. Use `MACOS_SKIP="dock text"`
  with macOS preview/apply to preserve preference groups independently.
  See [macOS preferences](install.md#curated-macos-preferences).

### Specialized utility or service host (optional)

`PROFILES=minimal` is intentionally not a developer persona; it uses the
existing macOS terminal/editor and installs only Git, jq and ripgrep plus
prerequisites. Do not mix it with developer personas. Optional tooling is still
selectable; for example a service host requiring a container engine:

```sh
make plan PROFILE=personal PROFILES=minimal CAPABILITIES=containers
make install PROFILE=personal PROFILES=minimal CAPABILITIES=containers
make check-profile PROFILE=personal PROFILES=minimal CAPABILITIES=containers
```

This selects OrbStack as well. Homebrew may install dependencies. Engine activation,
accounts, backups and service configuration are separate; check the OrbStack
licence. To use an existing manual or other engine, omit the containers capability;
resolve incompatible engine/client selections yourself instead of installing
another engine. Use `container-client` for a remote context where no existing
OrbStack conflicts. GUI preference changes are not needed on service hosts.

### Behavior and limitations

- `make profiles` lists the reviewed catalogue (`brew/profiles.json`).
  `make plan` only resolves choices and queries local installed inventory;
  it neither bootstraps Homebrew nor requests package downloads, upgrades or writes.
  Homebrew inventory commands may maintain their own metadata caches. It works as a static
  preview off Mac, but reports inventory unavailable. Before Homebrew is installed,
  inventory is unknown. Invalid selectors and policy/conflict blockers stop
  installation. No automatic profile detection or saved personal selection.
- Repeat the same explicit selection for `make install`. It uses the existing
  pinned Homebrew prerequisite bootstrap without its Seyal installation,
  a temporary deduplicated Brewfile (including the selected terminal/editor), and
  [Homebrew Bundle's no-upgrade mode](https://docs.brew.sh/Brew-Bundle-and-Brewfile).
  No package cleanup, forced upgrade, or uninstall is requested. Inherited Bundle cleanup/skip flags
  are not forwarded; conflicting Homebrew configuration-file options block setup
  without editing them. Homebrew may still need dependencies, and casks have their own installer behavior.
  Runtime installation invokes the existing mise/Rustup logic only for selected
  languages. Missing runtime defaults are explicitly created without replacing
  existing defaults. Continue to use project version files and reviewed projects.
- `make verify` adds configuration links and Git identity to the package inventory of `make check-profile`, which reports whether the selected top-level Homebrew packages
  are installed; it does not certify SDKs, runtime versions, VM isolation or app
  behavior. Follow [functional verification](install.md#functional-verification) for the shell, editor, terminal and selected runtimes. Manual steps remain visible. `make check PROFILE=personal|work`
  retains its old machine-bundle drift report and may show selective-only
  packages outside its legacy inventory.
- `make install` does not link Stow packages or change macOS defaults (use
  `make setup` or `make configure`); nothing here executes
  `Brewfile.local`, log in to agents/clouds, approve SDK licences, set up signing
  or start VMs. Personal tools and local overrides remain explicit. Use
  `make add` or reviewed local manifests separately. `make stow PACKAGES="..."` still links any package directly.
  Curated macOS user preferences are a separate explicit step; start with
  `make macos-plan` and see [the settings guide](install.md#curated-macos-preferences).
- Installing `ai`, `claude` or `codex` on the host does not enable broad
  permissions or apply security settings. Prefer the managed Lima guest where
  possible; see [sandboxed host agents](#sandboxed-host-agents). The optional
  UTM capability does not qualify privileged guest automation; see
  [desktop VM qualification](desktop-vms.md#qualification-proposal-privileged-automated-testing).
- Switching selection is additive; never uninstall packages automatically.
  After an interrupted setup rerun `make setup` (the selection is already saved) and
  complete listed manual steps; inspect partial effects first. No rollback of
  third-party installer effects is promised.

The selective catalogue intentionally leaves the legacy mixed Brewfiles intact.
Review shared declarations when changing either path; the selective fixture
tests cover overlapping capabilities and machine policy, not live availability
of every SDK or third-party cask. Fresh installation, repeat installation on
Apple Silicon, and individual platform/device setup still require qualification.
