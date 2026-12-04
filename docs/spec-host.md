# Managed development host

The supported host is native Apple Silicon macOS with Virtualization.framework
and Lima 2.3 or later. The minimal bootstrap installs only Xcode Command Line
Tools, native Homebrew and its Lima formula and dependencies. On first installation,
bootstrap downloads the upstream Homebrew installer at a fixed commit and checks
its SHA-256 before execution. Running regular
host bootstrap targets does not change the login shell, stow dotfiles, configure
accounts, set up global credentials, or enable scheduled jobs. Legacy setup is
available only through explicitly named legacy entry points.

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
memory can independently consume that headroom.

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

`shell` opens an interactive terminal as the unprivileged Linux `agent` user.
`exec -- COMMAND [ARG ...]` runs an exact argument vector as the same user
with inherited stdin/stdout/stderr and a clean guest environment. Both commands
start with an owner-only file creation mask.
`qualify` runs the repository guest qualification script through the
dedicated Lima administrator. No guest-produced content is executed on the
host. Lifecycle operations reject concurrent operations that would conflict
with an active managed command.
