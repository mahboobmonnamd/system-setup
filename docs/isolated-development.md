# ADR 001. Keep autonomous development off the Mac user account

## Scope and acceptance contract

The managed path targets an Apple Silicon Mac with hardware virtualization and a single human operator. The protected assets are the host home directory, Keychain, signing keys, browser sessions, personal documents, administrative control, and disk capacity. Treat repository code, dependencies, test suites and agent output as untrusted. The operator, pinned VM image, Lima, macOS, guest kernel and guest provisioning are trusted. A guest-kernel or hypervisor compromise is outside the guarantee. Treat interactive terminal output as untrusted. Keep clipboard-read, automatic link opening and privileged terminal integrations disabled in any optional host terminal app.

* H1. A fresh host bootstrap installs the minimum runtime, can run twice, and requires no global shell changes, SDKs, shared credentials, IDEs or background cloud sync. Historical profiles remain explicit.
* H2. The managed instance, its downloaded base, build caches and Lima state share a fixed 48 GiB storage envelope. One running guest per Mac operator. Reserve capacity at startup and expose status and shutdown. A full guest or failed install must preserve older work.
* G1. Before the first interactive session and after reboot, validate a separate non-administrative identity, the firewall, absence of host shares and agent sockets, and the usable developer tools. Refuse entry on drift. No workspace mounted from the host, requested host files copied into the guest, automatic local forwarding or host secrets in the guest environment.
* G2. Block new connections to the host loopback bridge, private networks and link-local metadata. Limit public egress to the protocols needed for source, tools, DNS and providers. Outbound web access can transmit everything the agent can read. Only import repositories and authorize credentials that may be disclosed within that trust domain.
* W1. A normal task has a registered Git checkout and a separate location for disposable build output. A live command holds a lease. Cleanup is restricted to managed, released data. A dry run or status must distinguish what is retained. Ignore age alone as evidence that code is disposable.
* R1. Recovery requires a successful encrypted external backup, an independently accessible key and a restore onto another destination. Demonstrate a local-only commit, stash, dirty tracked change, untracked and ignored files. Human sign-off covers personal data, credential recovery and any native workflows before erase.
* V1. Publish source, repeatable tests, independent review and exact evidence. Distinguish an automated fixture, a real local VM, a hosted test and the operator's actual restore.

## Why this design

| Option | What it provides | Decision |
| --- | --- | --- |
| Separate standard macOS user | Native Xcode and low overhead | Useful for human native work. Both users still share a kernel, installed services and storage. Application permissions and per-process sandboxes vary. |
| Docker/OrbStack/Colima on the developer account | Excellent build portability and warm caches | Existing tools can remain in separately approved human infrastructure profiles. Mounts and control sockets make permission to start containers a poor boundary for an autonomous caller. |
| Local Linux VM with dedicated account and bounded backing store | Local terminal latency, offline source retention and limits independent of the agent | Selected for a single trust domain. Requires ARM Linux tools. Provisioning can need external package services. Guest firewall integrity depends on guest kernel integrity. |
| Hosted workspaces or disposable CI | Physical separation from the laptop and predictable teardown | Preferred for reviewed native builds or parallel, mutually untrusted jobs. Requires connectivity, account policy and a budget. Never give a PR build a signing identity, write token or persistent self-hosted runner. |
| Per-task or macOS VM images | Stronger separation between jobs and local access to Xcode | More image storage, distinct credentials, concurrency and backup management. Revisit before mixing customers, trust levels or signing identities. |

Lima plain mode disables mounts, dynamic port forwarding, SSH agent forwarding and its guest daemon. Static forwards are still possible, so the managed template must omit them. Lima's default gateway can expose host loopback services. VZ with Lima 2.3 supports disabling that route; also filter new guest connections to nonpublic destinations. A guest firewall cannot classify a publicly addressed corporate VPN or host service as private solely by its IP. Disconnect such networks for agent sessions or enforce an external egress policy. [Plain mode](https://lima-vm.io/docs/config/plain/) · [User networking](https://lima-vm.io/docs/config/network/user/)

One reusable guest keeps dependency caches warm. All tasks inside it share the agent account; a branch, clone or Unix directory supplies no confidentiality between tasks. Keep one mutually trusted set of repositories in the guest. For another customer/security domain, use a separate remote environment or back up, verify and replace this instance. HTTPS and DNS remain outbound disclosure channels. Root-owned controls limit what a normal guest process can change. Broad GitHub PATs, SSH agent forwarding, personal cloud logins and signing keys defeat this design.

The historical personal OrbStack policy in the original repository applies to platform deployment and the work profile selects Colima. This decision addresses the developer-agent boundary only. A project that depends on native code signing, accessibility permissions or macOS UI needs a separately provisioned human-operated Mac or a disposable macOS runner. Run unit and UI tests there on a reviewed commit with read-only repository permissions. Keep interactive signing outside the guest. [GitHub-hosted runners](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners)

## Production references

The host contract, guest contract and workspace contract are maintained beside their implementation. The reset runbook covers actual-machine recovery. Upgrading a VM template, image, agent package or installer requires rerunning qualification with synthetic data before authorizing credentials.

## Daily workflow reassessment at d01b095

The base concern about terminal access was justified. The minimal manifest now installs cmux and Herdr, and a Herdr pane can run `devctl shell`. This validates the transport path and keeps the terminal on the host. It does not install or activate the repository's Herdr configuration, restore semantics or notification plugins. Those integrations need separate acceptance before describing them as configured.

Claude Code is not provisioned in the guest. The legacy personal profile still offers Claude Code as a host application, which can access the signed-in host user's files and credentials. Keep it out of the default managed workflow. A guest Claude Code package and provider login need a pinned installer, a supported update method, and the same actual sandbox and credential tests as Codex. This remains an optional-tooling gap.

The 30 GiB root disk is a hard cap inside the 48 GiB host image and was tested under allocation pressure. That bound protects host capacity, but does not provide task-level or user-selectable sizing. The VM resources are fixed at four CPUs, 8 GiB RAM and 30 GiB disk. Users cannot select a different safe profile or migrate existing guest data through a supported command. This is an accepted limitation only for a fixed-profile pilot. Before using larger SDKs, databases or parallel builds routinely, add validated resource profiles and a cold-backup migration command.

Checkout retirement deliberately remains explicit. Each task retains ignored, untracked, stashed and unpublished material. The operator can archive the entire checkout and verify it before removing it, but the manager has no safe archive-and-retire operation. A retained checkout can continue consuming the guest cap. The seven-day cleanup removes only caches after release because age and Git merge state cannot establish that all local data is recoverable.

Application manifests were reviewed independently. The new default host manifest contains only Lima, cmux and Herdr. The old broad Brewfiles remain reachable solely through explicitly named `legacy-*` targets. Their presence remains an install risk when a user invokes that opt-in path. Review those lists before using a legacy target, and migrate only the individual packages still needed into an explicit profile.
