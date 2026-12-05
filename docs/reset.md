# Reset and recovery runbook

## Before touching the current installation

- [ ] Record the Git commit of this setup, macOS and Lima versions, intended personal/work profile, important native tools and project-specific build commands in your **private** recovery record. Include how to reach that record from another device.
- [ ] Stop launches of new agent tasks. Save editor buffers, quit agents and pause background syncs before the final copy. Export consistent database dumps with their native tools. Stop container workloads and record which named volumes, secrets and databases need an application-level restore.
- [ ] List container volumes with `docker volume ls` and `docker system df -v`. Erasing deletes them. Export each one you need with the database's own tools or by copying its contents out, and test the restore; do not assume Time Machine holds a usable copy of an engine's disk.
- [ ] On the Mac, privately inventory repository locations under Developer, Codex worktrees, other accounts or volumes, personal documents, Desktop/Downloads, photos, mail, Notes/Obsidian, app databases and cloud-only placeholders. Download important cloud-only items or verify an independent cloud recovery. Use Finder/Storage for locations blocked by privacy controls. A successful scan of one directory does not cover the whole Mac.
- [ ] In each known repository record `git worktree list --porcelain`. Include worktrees outside the repository directory, their common Git directory, bare mirrors, submodules and LFS objects. Inspect pending changes, ignored and untracked files, stashes, all local refs and reflogs. Fetch and compare to the expected remotes. Make a filesystem copy of unpublished data even if you have pushed the main branch. A bundle of refs misses working files and may miss reflog-only objects.
- [ ] Record needed SSH identities and signing verification keys, certificate chains, provisioning profiles, VPN and trusted account access. Use a password manager or a separately encrypted medium for recovery codes, keys that must be retained, backup passwords and FileVault recovery. Verify MFA/recovery from a second device. Plan revocation/reissue of broad agent-accessible tokens, keys and OAuth grants with each provider. Check the replacement works before revoking the only recovery credential.
- [ ] Use a suitably sized external disk and turn on **Encrypt Backups** in System Settings → General → Time Machine. Review exclusions, complete the backup and inspect the latest successful backup time. Keep an additional encrypted copy of irreplaceable material and a separately retrievable password. Do not format or reuse a disk holding the only copy. [Apple backup instructions](https://support.apple.com/en-gb/104984)
- [ ] If a managed guest already exists, save its work with the procedure under [Guest work](#guest-work). A copy of the guest's disk files or a Time Machine snapshot is not a tested way to recover it.

## Prove the backup is usable

- [ ] Eject and reconnect the external backup. Unlock it with the independently stored password. Use Time Machine to restore representative files to a **different** directory or a spare Mac/account. Locate the intended backup date. Open a personal document, vault attachment and project-specific asset. Compare content hashes or use `cmp` against originals. Verify modes, symlinks, xattrs/ACLs where the application depends on them.
- [ ] Restore at least one whole repository common directory and its linked checkouts. On a separate machine, or with original paths unavailable, run `git worktree repair PATH_TO_RESTORED_LINKED_WORKTREE` from the restored main checkout if paths moved. Run `git fsck --full`, inspect history/stash and compare dirty, untracked and ignored files against the originals. Verify LFS content, submodules and private-repository access separately when used. Avoid running unreviewed repository hooks/build scripts as the host user.
- [ ] Restore a database dump into an isolated instance and query a known record. Reopen critical work with the intended application. Verify access to Apple Account, password manager, source hosting and signing/release accounts. Record the date, tested items, backup identity, failures and owner privately.
- [ ] Rehearse the target development workflow with a scratch repository before erasing. Include any project-specific native tests. The synthetic encrypted drill can be repeated with `bash tests/recovery-macos.sh` on a Mac. It uses an ephemeral key and generated data.
- [ ] The owner authorizes erasure only after the real restore and required workflow checks pass. Keep the old backup disconnected during setup. Use the macOS **Erase All Content and Settings** assistant on a supported Mac. [Apple erase instructions](https://support.apple.com/en-us/102664)

## Reinstall

1. Complete Setup Assistant, enable FileVault and install OS updates. Restore personal files selectively. Restoring the old applications, login items, LaunchAgents, caches and shell configuration wholesale can restore the original exposure and disk use. [Apple migration options](https://support.apple.com/guide/mac-help/transfer-information-mac-computer-device-mh27921/mac)
2. Follow the [installation and daily workflow](../README.md). Qualify the guest before enrolling accounts. Keep host sudo, Apple signing and personal cloud tokens outside it. Review the macOS application firewall in System Settings → Network → Firewall and enable it for the reset baseline. Inspect Login Items, Sharing/Remote Login, Full Disk Access, Accessibility and Screen Recording for restored apps. Enable only those needed for a human-operated workflow.
3. Restore source under the guest account; for pushed branches, clone again. For an archive, inspect contents inside the guest, using a new empty guest directory owned by the agent. Rebuild caches. Verify private-repo fetch and branch push using a limited credential. Check the provider's revocation path.
4. Restore other tools only when a concrete workload requires them. Rehearse affected native Xcode, simulator, signing and device workflows independently. Keep both the backup and recovery record until the new machine has been used successfully and has completed its own backup.

## Guest work

The guest is rebuildable. Only the work inside it needs saving.

1. Push every branch you can. Export databases and container volumes with their own tools. Inventory ordinary guest ~/Developer checkouts as well as managed tasks; devctl archive covers independent-clone managed tasks only. Registered linked-worktree tasks must be backed up with their entire shared repository and all linked checkouts; see [workspace backup limitations](guest-workspace.md#5-archive-before-reset--important-limitation). Verify a restore before erase. For ordinary checkouts with unpublished files, create a guest-side tar archive of the complete checkout (including .git and ignored files), with agents stopped, and transfer to an approved encrypted backup destination using a separately authorized mechanism. Verify restore before erase; do not assume a successful push includes these files. If no verified transfer is available, do not erase.
2. Close each independent-clone task's sessions and copy it out: `./scripts/devctl archive TASK /Volumes/ENCRYPTED/NEW-NAME.tar.gz`. The file is created owner-only, never overwrites, is checked for gzip integrity and is not unpacked. It holds the checkout and files beside it, not caches, credentials or other guest state. Treat it as sensitive and untrusted.
3. Record the printed SHA-256. Restore with tar inside a guest, as the unprivileged account, and check the work there before relying on the archive.
4. If the guest's disk is full, finish closed tasks and run `guest-workspace clean --min-age-days 0`. Never infer permission to delete source from age, disk pressure or a successful push. Archive the work (step 2) before running `devctl up` with new sources: a provisioning attempt that fails on a full disk removes the ready marker, and then only `devctl archive` is admitted.

### A guest made by an earlier revision

Earlier revisions kept the guest inside `~/.devbox/container.sparseimage`. This revision creates its own guest beside it and never opens, changes or deletes that file; `devctl status` reports it, and `devctl up` refuses while it is still attached, because its guest may be running. To stop or recover it, stop any new guest, then use the last revision that managed it:

```sh
git worktree add ../system-setup-earlier cca9af8
```

```sh
../system-setup-earlier/scripts/devctl up
```

```sh
../system-setup-earlier/scripts/devctl exec -- guest-workspace list
```

If provisioning fails there, `devctl archive` still works while that guest is running. Archive each task you need with that checkout's `devctl archive`, stop it with its `devctl stop`, verify the archives, and only then delete the image yourself. Starting the earlier revision needs 65 GiB of free host space.

## Updates

Before a VM template change or a Lima major upgrade, archive your tasks. Run `python3 tests/live_vm.py --disposable --home DIR` first, where DIR is an empty 0700 directory outside your home, short enough for the 104-byte socket path, such as one under `/private/tmp`. Ubuntu runs its configured unattended security updates while the guest is online; schedule a stop and start after kernel upgrades. Change a pinned version and its digest together.
