# Shared workspace mode (experimental)

A fresh guest may be created with `devctl up --shared`. The existing default remains isolated; `devctl up --isolated` explicitly chooses it for a new guest. Neither command converts or deletes an existing VM. See [Lima plain mode](https://lima-vm.io/docs/config/plain/).

## Storage

- Mac: `~/Developer` is ordinary source and is not shared; `~/Developer/Developer-vm` is the shared directory.
- Mac convenience: `devctl shared-path` prints the share. Use `open "$(devctl shared-path)"` in a Mac terminal after reviewing the directory.
- Linux: `~/Developer` (the guest's own path) links to `/mnt/devbox-shared`.
- Plain Python venv, Node `node_modules` and other project-local build artifacts need project-specific configuration or separate platform checkouts. Host edits are not coordinated with the guest: never run concurrent Git/build writers against one checkout. Mac backups must include the shared directory.
- All guest agent processes can read and write the entire Mac `~/Developer/Developer-vm`. Keep credentials and the trusted `~/system-setup` installation outside it, including the source of linked Mac dotfiles . Agent-created Git configuration, hooks, symlinks, scripts and IDE tasks are untrusted on the host. Review before running.

## Before recreating

Recover files with `devctl pull-file` and `devctl pull-dir`, and push branches with Git. Verify copies and uncommitted/ignored/staged data before deleting anything. VM login/session history and container volumes are separate. For a guest created with the earlier experimental mount, use its previous trusted controller revision for recovery and check Mac source under `~/Developer/agent-shared`. No command here deletes the old instance. After manually removing the old instance and installing reviewed changes, create with `devctl up --shared`, qualify with `devqualify`, then enroll credentials and log in. The host mode record is private and persisted.

## Qualification

Run the existing disposable Lima suite for isolated mode, and `python3 tests/live_shared_vm.py --disposable --home NEW_PRIVATE_EMPTY_DIR` for a separate disposable shared-mode run. Verify actual mount tag and Apple VZ permissions for non-admin agent, bidirectional write, rename and locking, no unrelated mounts, host loopback and port forwarding denial, no host credentials, Rosetta/containers, case collisions, mount loss, reboot, clone and branch operations, Herdr in the guest and Seyal on the Mac, recovery and backup on both OSes. Benchmark representative project builds. Treat it as experimental: do not use it on a real workstation until the disposable runs above have passed and been independently reviewed. Additional per-project allowlisting is future work; 

Mount identity follows [Lima 2.3 MountTag](https://github.com/lima-vm/lima/blob/v2.3.0/pkg/limayaml/defaults.go#L108-L113) (first eight bytes of SHA-256 of the expanded host path, colon and guest mount point). The trusted host supplies the expected tag, not the guest. [Apple VZ](https://developer.apple.com/documentation/virtualization/vzvirtiofilesystemdevice) accesses host files as the effective Mac user and ignores guest chown; the guest write/rename/delete probe and disposable host/guest interoperability checks are still required. No blanket permission changes are used.

For Cursor on a shared checkout, run Serena registration from macOS; a guest-local executable/configuration path cannot be used by the Mac client. Serena's navigation-oriented configuration is not a security sandbox: review project settings before activation. Native and guest agent sessions must be qualified on the actual clients separately.
