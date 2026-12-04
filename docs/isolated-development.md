# ADR 001. Keep autonomous development off the Mac user account

This record covers where an autonomous agent runs when a local VM is allowed. Human development stays native on the Mac, and machines that cannot run a VM use another mode: see [ADR 002, development modes](development-modes.md).

## Scope and acceptance contract

The managed path targets an Apple Silicon Mac with hardware virtualization and a single human operator. The protected assets are the host home directory, Keychain, signing keys, browser sessions, personal documents, administrative control, and disk capacity. Treat repository code, dependencies, test suites and agent output as untrusted. The operator, pinned VM image, Lima, macOS, guest kernel and guest provisioning are trusted. A guest-kernel or hypervisor compromise is outside the guarantee. Treat interactive terminal output as untrusted. Keep clipboard-read, automatic link opening and privileged terminal integrations disabled in any optional host terminal app.

* H1. A fresh host bootstrap installs the minimum runtime, can run twice, and requires no global shell changes, SDKs, shared credentials, IDEs or background cloud sync. Lima (`make vm`) and the human development tools (`make dev`) are separate, explicit targets.
* H2. The guest has fixed CPU, memory and disk limits. One running guest per Mac operator. Startup requires enough free host space, and status and shutdown are always available. A full guest or failed install must preserve older work.
* G1. Before the first interactive session and after reboot, validate a separate non-administrative identity, the firewall, absence of host shares and agent sockets, and the usable developer tools. Refuse entry when provisioning, the firewall or the account differs from these sources; the acceptance script checks shares and sockets when run. Edits to the instance's own Lima settings by the operator are not detected, and a changed template reaches only a newly created guest. No workspace mounted from the host, requested host files copied into the guest, automatic local forwarding or host secrets in the guest environment.
* G2. Block new connections to the host loopback bridge, private networks and link-local metadata. Limit public egress to the protocols needed for source, tools, DNS and providers. Outbound web access can transmit everything the agent can read. Only import repositories and authorize credentials that may be disclosed within that trust domain.
* W1. A normal task has a registered Git checkout and a separate location for disposable build output. A live command holds a lease. Cleanup is restricted to managed, released data. A dry run or status must distinguish what is retained. Ignore age alone as evidence that code is disposable.
* R1. Recovery requires a successful encrypted external backup, an independently accessible key and a restore onto another destination. Demonstrate a local-only commit, stash, dirty tracked change, untracked and ignored files. Human sign-off covers personal data, credential recovery and any native workflows before erase.
* V1. Publish source, repeatable tests, independent review and exact evidence. Distinguish an automated fixture, a real local VM, a hosted test and the operator's actual restore.

## Why this design

| Option | What it provides | Decision |
| --- | --- | --- |
| Separate standard macOS user | Native Xcode and low overhead | Useful for human native work. Both users still share a kernel, installed services and storage. Application permissions and per-process sandboxes vary. |
| Docker/OrbStack/Colima on the developer account | Excellent build portability and warm caches | Existing tools can remain in separately approved human infrastructure profiles. Mounts and control sockets make permission to start containers a poor boundary for an autonomous caller. |
| Local Linux VM with a dedicated account and fixed size | Local terminal latency, offline source retention and limits independent of the agent | Selected for a single trust domain. Requires ARM Linux tools. Provisioning can need external package services. Guest firewall integrity depends on guest kernel integrity. |
| Hosted workspaces or disposable CI | Physical separation from the laptop and predictable teardown | Preferred for reviewed native builds or parallel, mutually untrusted jobs. Requires connectivity, account policy and a budget. Never give a PR build a signing identity, write token or persistent self-hosted runner. |
| Per-task or macOS VM images | Stronger separation between jobs and local access to Xcode | More image storage, distinct credentials, concurrency and backup management. Revisit before mixing customers, trust levels or signing identities. |

Lima plain mode disables mounts, dynamic port forwarding, SSH agent forwarding and its guest daemon. Static forwards are still possible, so the managed template must omit them. Lima's default gateway can expose host loopback services. VZ with Lima 2.3 supports disabling that route; also filter new guest connections to nonpublic destinations. A guest firewall cannot classify a publicly addressed corporate VPN or host service as private solely by its IP. Disconnect such networks for agent sessions or enforce an external egress policy. [Plain mode](https://lima-vm.io/docs/config/plain/) · [User networking](https://lima-vm.io/docs/config/network/user/)

One reusable guest keeps toolchains and container images warm; build caches are per task. All tasks inside it share the agent account; a branch, clone or Unix directory supplies no confidentiality between tasks. Keep one mutually trusted set of repositories in the guest. For another customer/security domain, use a separate remote environment or back up, verify and replace this instance. HTTPS and DNS remain outbound disclosure channels. Root-owned controls limit what a normal guest process can change. Broad GitHub PATs, SSH agent forwarding, personal cloud logins and signing keys defeat this design.

The personal OrbStack policy in the original repository applies to platform deployment and remains available through `make personal`; company laptops use Colima from `make work` once IT approves a VM. This decision addresses the developer-agent boundary only. A project that depends on native code signing, accessibility permissions or macOS UI needs a separately provisioned human-operated Mac or a disposable macOS runner. Run unit and UI tests there on a reviewed commit with read-only repository permissions. Keep interactive signing outside the guest. [GitHub-hosted runners](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners)

## Maintenance

The guest contract is [`vm/SPEC.md`](../vm/SPEC.md); host and workspace behaviour is described by `devctl --help`, `guest-workspace --help` and their tests. Before trusting a changed template, image, agent version or installer with credentials, run `python3 tests/live_vm.py --disposable --home DIR` against a disposable guest. The [reset runbook](reset.md) covers recovery.

Earlier revisions of this design added a fixed-size disk image around Lima, resource presets with a migration journal, and a command that deleted checkouts after proving them redundant. All three were removed: Lima already bounds the guest, and the extra machinery cost more to keep correct than it saved.

## Daily workflow

cmux on the Mac, then `devctl shell`, then Herdr inside the guest. Running the multiplexer beside the agents lets it detect their state and keeps panes alive after the host tab closes. The host Herdr stays for human terminals. Guest Herdr does not restore agents automatically, because a restored process would start outside its task lease. cmux workspace restore and notification delivery through the SSH session are not qualified.

Claude Code and Codex are both installed in the guest. Autonomy comes from the VM boundary: inside it either agent may run without approval prompts. Claude Code documents that mode for isolated environments; this guest still has public HTTPS egress, so a prompt-injected agent can transmit anything the `agent` account can read. Limit what is enrolled there. [Claude Code permission modes](https://code.claude.com/docs/en/permission-modes)

Process control has three levels: a systemd scope per task run, `devctl stop --force` for the whole guest, and fixed VM limits on CPU, memory and disk. Each run is capped at 75% of guest memory and 8192 processes, so one run cannot take everything, but concurrent tasks share the rest: one task can still slow or starve another inside the guest, never the Mac beyond the VM's allocation. Containers and `systemd-run --user` jobs are outside the run's scope.

The guest's size is fixed in `vm/lima.yaml`. Source is never deleted automatically: age and merge status prove nothing, so the operator archives or deletes a checkout. [Lima disk](https://lima-vm.io/docs/config/disk/)

Applications are covered in [application decisions](applications.md).
