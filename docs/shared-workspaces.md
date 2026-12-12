# Shared macOS workspace mode — proposed, not enabled

## Problem

Generated files and unpublished changes in the guest are difficult to access from Finder and native tools. A single physical copy of source is desirable, but the current isolation contract explicitly denies host directory sharing. File transfer is implemented separately; no existing guest or mount configuration is changed by this PR.

## Architecture decision required for shared mode

Lima plain mode ignores mounts and cannot be changed on an existing instance ([upstream documentation](https://lima-vm.io/docs/config/plain/)). Introduce a separately created, opt-in VZ instance with VirtioFS, explicit writable allowlisted host paths (initially a dedicated directory under ~/Developer, never the entire home or system-setup checkout), explicit empty/default-deny unrelated integrations, and independent state/stamps/locks. Retain the existing plain isolated instance, including all unpublished source, until migration is independently verified. Mount at a new guest path, never over existing ~/Developer.

The host share is a trust boundary: agents may alter/delete every shared file, modify build scripts and Git hooks, or read project secrets. VM isolation does not make shared data safe. Mounting all ~/Developer would expose all projects and potentially the trusted provisioning checkout. Never share credentials, host agent configuration, or management code. Do not use shared mode as an equivalent confidentiality boundary.

## Implementation and acceptance gates (remaining)

- Validate actual installed Lima support, UID/GID mapping for the separate agent (not devadmin), ownership, executable bits, symlink containment, case-sensitive collisions, atomic rename, flock, host filesystem semantics and service/socket exposure. Verify no unintended host mounts, port forwards, host agent sockets, host loopback, DNS proxy or credentials. Admission must refuse unexpected mounts, missing mount and unsafe configuration; do not merely relax the existing acceptance test.
- Route devctl, shell aliases, Herdr, DevMonitor and ws explicitly to the selected instance. Separate lifecycle locks and admission identity. No automatic instance switching or provisioning on recovery. Existing isolated defaults remain.
- Separate workspace checkout and repository object storage from Linux-only leases, metadata, caches, runtime installations, databases and containers. For shared worktrees qualify Git pointer portability on both OSes, locking, concurrent task ownership and clean/finish behavior; use independent clones as fallback if linked worktrees cannot be portable. Keep Rust target and platform-specific dependencies separate. Show source location and storage mode in list/top and host monitor.
- Provide non-destructive migration for ordinary clones and managed linked worktrees; preserve staged, dirty, untracked, ignored files, unpublished refs, reflogs and stashes. Back up first, reject collisions, verify hashes and Git state, rehearse recovery and keep original guest untouched. No automatic overwrite, delete or host execution.
- Add fixtures and disposable Mac/Lima acceptance including bidirectional editing, binary output, host private-path denial, mount loss, reboot, concurrent worktrees, backup/restore and isolated-mode regression. Measure build and filesystem performance. Independent review and explicit owner approval are required before enabling any writable share.

## Current workaround

Use devctl pull-file for an individual artifact, pull-dir for an idle ordinary directory and archive-all for managed linked worktrees. These commands do not provide a live share.
