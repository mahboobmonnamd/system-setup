# Shared workspace mode (experimental)

A fresh guest may be created with `devctl up --shared`. The existing default remains isolated; `devctl up --isolated` explicitly chooses it for a new guest. Neither command converts or deletes an existing VM. See [Lima plain mode](https://lima-vm.io/docs/config/plain/).

## Storage

- Mac: `~/Developer` is ordinary source and is not shared; `~/Developer/Developer-vm` is the shared directory, and `~/Developer/Developer-vm/.devbox-workspaces/TASK/checkout` is a managed task.
- Mac convenience: `devctl shared-path` prints the share, `devctl shared-path TASK` prints a managed checkout. Use `open "$(devctl shared-path TASK)"` in a Mac terminal after reviewing the directory.
- Linux: `~/Developer` (the guest's own path) links to `/mnt/devbox-shared`; managed source is `/mnt/devbox-shared/.devbox-workspaces`.
- `ws start` rejects case/Unicode-colliding paths before checking out a shared task (use isolated mode for those repositories). Each shared ws task uses an independent clone and unique workspace branch; avoids absolute linked Git metadata that cannot be read on both OSes. Registry and lifecycle markers are shared; live leases, the maintenance gate, task caches and agent runtime/credentials stay in Linux. Existing isolated worktrees remain unchanged. Host edits bypass guest leases: never run concurrent Git/build writers against one checkout.
- `ws run` keeps Rust targets, uv project virtual environments, Python bytecode and package caches guest-local. Plain Python venv, Node `node_modules` and other project-local build artifacts still require project-specific configuration or separate platform checkouts; npm cache does not isolate installed modules. Cache cleanup only removes released Linux caches. Mac backups must include the shared directory; archive-all still works when idle.
- All guest agent processes can read and write the entire Mac `~/Developer/Developer-vm`. Keep credentials and the trusted `~/system-setup` installation outside it, including the source of linked Mac dotfiles and the monitor’s controller. Agent-created Git configuration, hooks, symlinks, scripts and IDE tasks are untrusted on the host. Review before running.

## Before recreating

Recover files with `devctl pull-file`, `devctl pull-dir` and `devctl archive-all`. Verify archives and uncommitted/ignored/staged data before deleting anything. VM login/session history and container volumes are separate. For a guest created with the earlier experimental mount, use its previous trusted controller revision for recovery and check Mac source under `~/Developer/agent-shared`. No command here deletes the old instance. After manually removing the old instance and installing reviewed changes, create with `devctl up --shared`, qualify with `devqualify`, then enroll credentials and log in. The host mode record is private and persisted.

## Qualification

Run the existing disposable Lima suite for isolated mode, and `python3 tests/live_shared_vm.py --disposable --home NEW_PRIVATE_EMPTY_DIR` for a separate disposable shared-mode run. Verify actual mount tag and Apple VZ permissions for non-admin agent, bidirectional write, rename and locking, no unrelated mounts, host loopback and port forwarding denial, no host credentials, Rosetta/containers, case collisions, mount loss, reboot, workspace clone and branch operations, cache cleanup, monitor/Herdr/cmux, recovery and backup on both OSes. Benchmark representative project builds. Treat it as experimental: do not use it on a real workstation until the disposable runs above have passed and been independently reviewed. Additional per-project allowlisting is future work; the first implementation deliberately persists task lifecycle markers with shared source, while live locks stay VM-local.

Mount identity follows [Lima 2.3 MountTag](https://github.com/lima-vm/lima/blob/v2.3.0/pkg/limayaml/defaults.go#L108-L113) (first eight bytes of SHA-256 of the expanded host path, colon and guest mount point). The trusted host supplies the expected tag, not the guest. [Apple VZ](https://developer.apple.com/documentation/virtualization/vzvirtiofilesystemdevice) accesses host files as the effective Mac user and ignores guest chown; the guest write/rename/delete probe and disposable host/guest interoperability checks are still required. No blanket permission changes are used.

For Cursor on a shared checkout, run Serena registration from macOS; a guest-local executable/configuration path cannot be used by the Mac client. Serena's navigation-oriented configuration is not a security sandbox: review project settings before activation. Native and guest agent sessions must be qualified on the actual clients separately.
