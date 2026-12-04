# Managed development host

The supported host is native Apple Silicon macOS with Virtualization.framework
and Lima 2.3 or later, installed by `make vm`. The core bootstrap installs only
Xcode Command Line Tools, native Homebrew, Herdr, cmux and their dependencies,
so it also serves machines where local VMs are not allowed. On first installation,
bootstrap downloads the upstream Homebrew installer at a fixed commit and checks
its SHA-256 before execution. Running regular
host bootstrap targets does not change the login shell, stow dotfiles, configure
accounts, set up global credentials, or enable scheduled jobs. Host settings,
dotfiles and applications are separate opt-in targets.

The managed Lima home holds exactly one instance named `agent`. An APFS
sparseimage with a 48 GiB virtual capacity contains its disks, logs, caches,
SSH identity, temporary storage, and Lima configuration. The host does not
mount the guest Linux filesystem. The image and its enclosing directory under
the user's home have owner-only permissions. A short mountpoint keeps the Lima
socket paths below the macOS limit. Create and every stopped-to-running transition require at least 65 GiB
available on the backing volume, reserving the full image budget, 1 GiB
for disk-image overhead, and 16 GiB of host headroom. Already allocated image
blocks do not count toward the reservation because APFS copy-on-write and
snapshots can retain overwritten blocks. External host writes and OS virtual
memory growth can still consume that reserve after startup.

Resources are selected from three bounded presets, stored in a private profile
record inside the managed image: `small` (2 CPUs, 6 GiB RAM, 30 GiB disk),
`standard` (4 CPUs, 8 GiB RAM, 30 GiB disk), and `large` (6 CPUs, 12 GiB RAM,
40 GiB disk). The 40 GiB root maximum leaves 8 GiB inside the fixed 48 GiB
image for Lima state, logs, package metadata and temporary files. Startup keeps
the same 65 GiB host free-space reserve for every preset. `devctl configure
PROFILE` chooses a preset before creation or migrates a stopped existing
instance through Lima's supported resource edit. CPU and memory can move in
either direction. Lima does not support shrinking the primary disk, so the
disk size can only increase for an existing instance; selecting a smaller-disk
preset after using a larger one is rejected without changing the guest. Take a
cold image backup before any configuration change that grows the disk.

Existing instances without a profile record are interpreted as `standard`,
matching the original pinned template. Configuration changes require the VM to
be stopped, use a validated preset, retain the same trusted network and mount
settings (the one addition is the read-only Rosetta share, which `configure`
turns on for a guest made from the earlier template), and update the managed configuration stamp only after Lima succeeds.
An owner-only pending-profile journal is written before the edit. If Lima or the
host is interrupted, ordinary admission stays blocked and retrying
`devctl configure PROFILE` resumes the recorded target idempotently before
sealing the new configuration. A conflicting requested profile is rejected
until the pending migration completes.
The effective resource values are shown by `devctl status` when storage is
attached.

Only the repository Lima template may create the managed instance. Do not
adopt an existing instance, silently reconcile instance edits, allow global
Lima template overrides, use host agent forwarding, or pass caller-side
Lima/SSH/proxy variables. A generated configuration and its source template are
recorded at creation. Edited configuration, ambiguous storage identification,
or incomplete creation aborts normal operation. Keep existing guest data in
place when refusing an operation.

`scripts/devctl up` creates or starts the instance, applies trusted guest
provisioning on initial bring-up or after a failed attempt, and checks readiness.
Provisioning input comes only from repository files sent through stdin. Bulk
provisioning output stays in the guest's root-only log. A 15-minute host
deadline bounds the SSH call. The host records successful provisioning against
the corresponding source bytes. A failed attempt never grants task admission.
Admission requires a running managed VM, the root-owned readiness marker, and an active guest
firewall. The installed configuration must match the repository SHA-256 and the
effective rules must match the root-owned normalized snapshot. The account must
have only its own group, a locked password, and an explicit SSH login denial.
Admission requires sudo's explicit policy denial as well as a failed attempt to
run a harmless command through sudo as the agent. `status` reports the managed
state without attaching storage or starting the VM. `stop` stops and detaches managed storage.

`backup FILE` copies the detached image to a new owner-only file and reads the
copy back. Interrupted first creation is discarded on the next `up`, because
that instance never booted. A pending resource migration can be resumed or
returned to the previous profile. No session starts while a lifecycle change
holds its lock. `archive` needs only a running, verified instance and sends the checkout's
own exporter with the request, so work can be recovered when provisioning is
stale or failing.

`run TASK -- COMMAND [ARG ...]` attaches the terminal to one leased task
command. `archive TASK FILE` streams a closed checkout into a new host file.
`stop` refuses while sessions are open; `stop --force` does not wait for them,
falls back to Lima's forced stop when a graceful one fails, ignores
configuration drift for the shutdown only, and detaches after clients exit. It
still excludes a concurrent `up` or `configure`. Work running in a detached
guest multiplexer holds no host lock, so an ordinary `stop` ends it.

`shell` opens an interactive terminal as the unprivileged Linux `agent` user.
`exec -- COMMAND [ARG ...]` runs an exact argument vector as the same user
with inherited stdin/stdout/stderr and a clean guest environment. Both commands
start with an owner-only file creation mask.
`qualify` runs the repository guest qualification script through the
dedicated Lima administrator. No guest-produced content is executed on the
host. Lifecycle operations reject concurrent operations that would conflict
with an active managed command.
