# Qualification record

## Repeatable commands

Run these from the reviewed checkout. Unit fixtures use Python 3.11 or newer. Production host management uses the macOS Command Line Tools Python. ShellCheck is a verification dependency.

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
shellcheck scripts/bootstrap.sh vm/accept.sh vm/provision.sh tests/recovery-macos.sh
bash tests/recovery-macos.sh
./scripts/devctl up
./scripts/devctl qualify
python3 tests/live_vm.py --disposable
./scripts/devctl qualify
./scripts/devctl stop
```

Use the live smoke only with an expendable guest: it creates synthetic data and stops and restarts the selected VM. The offline recovery rehearsal creates its own encrypted disk and scratch Git repository. No provider credential is required for either test.

## Operator acceptance

| Gate | Required observation |
| --- | --- |
| Host installation | On a fresh supported Mac, run the reviewed bootstrap twice. Only the host bundle and dependencies are installed. New shells do not automatically start agents or source the old secret environment. |
| Guest boundary | Check identity, groups, denial of sudo, host shares, raw sockets, host credentials and service exposure. Run the live loopback and port probes. Repeat after stop/start. |
| Resource limits | Verify the managed mounted image is 48 GiB and the selected bounded profile matches guest CPUs, RAM and root disk. Check the 40 GiB maximum, low-space admission denial and ability to copy a stopped image. |
| Development | Complete local clone, edit, compile, test and export/push on a scratch repo. Enroll a limited provider project in the guest. Run one real agent request, check actual model access, and verify repository credential scope/revocation on the provider. Run project-specific macOS builds externally. |
| Lifecycle | Active work and release grace survive cleanup. Expired caches disappear. Unpublished source, ignored files, stash and local commits survive restart and collection. |
| Recovery | Verify the encrypted synthetic rehearsal, then restore representative personal files, guest data and native application state from the actual external backup. Record results privately. |

## Recorded evidence

The VM lifecycle implementation at `1836174` and the subsequent pinned CLI update were exercised on 2026-12-04 on a 24 GiB Apple Silicon Mac. Local tests used an official SHA-256-verified Lima 2.3.0 binary and a fresh state directory under scratch storage. Those two paths were substituted in a test driver to avoid installing into the active workstation. The production storage, creation, provisioning, admission, command transport, qualification and stop/start methods ran unchanged.

| Gate | Observed result |
| --- | --- |
| H1 | Hosted macOS ARM64 ran the normal minimal bootstrap twice with CLT and Homebrew preinstalled, found Lima, and reported `agent: not created`. This covers idempotent installation on a clean hosted runner. Setup Assistant, the CLT dialog and first-time Homebrew installation on an erased personal Mac are manual. |
| H2 | Real APFS attach/detach, 48 GiB image capacity, owner-only host state and image, managed Ubuntu download with digest verification, VZ boot and guest capacity were exercised. A separate native storage fixture rejected a group-readable backing file. The 65 GiB refusal is covered by a free-space fixture; no production volume was filled for this test. |
| G1/G2 | The live guest passed sudo denial, direct agent SSH denial, effective firewall comparison, private mounts and raw-socket checks, active filtering of IPv4/IPv6 test destinations, public DNS and HTTPS and rootless Podman. Real loopback listeners tested both directions. The agent command preserved exit status, arbitrary argv and binary streams and stripped synthetic host secrets. The final pinned CLI reported 0.174.0. Ubuntu required its packaged Bubblewrap AppArmor profile for actual command execution. The global user-namespace restriction stayed enabled, and the Codex sandbox ran commands as the agent. Qualification succeeded after a stop/start. |
| W1 | A real Git checkout retained local commits, stash, dirty, ignored and untracked files after guest restart and release. The installed systemd cleanup service ran as the agent and removed the expired synthetic task cache. The timer was active; expiry was simulated by dating the synthetic release marker eight days back. |
| R1 | A real AES-256 APFS image was detached, reopened read-only and restored with the source path offline. Git worktree repair, object checks and byte comparisons verified local-only work and a symbolic link. This rehearsal used synthetic data. |
| V1 | Independent Astra source review and isolated fixtures identified a weak effective-firewall check, inconsistent rootless environment, and a low-space recovery gap. These led to rule comparison and account admission, a guest runtime directory on real entry, and a documented detached-image recovery path. Real Ubuntu testing also exposed sudo exit semantics and a distribution-enabled rootful Podman socket. Regression cases cover both. |

The 28 fixtures at `1836174` passed on the local Mac, in an actual HTTPS clone of the published branch inside the guest, and in independent Astra review under umask 0002. Subsequent fixtures cover the CLI update, its working Linux sandbox and fail-closed provisioning timeout. Independent review ran 30 fixtures at ce99ec9; all 31 passed locally after the timeout fix. The live runner measured four CPUs, approximately 8 GiB RAM and the 30 GiB root block device, and compiled and executed C inside a leased task cache. The hosted Linux and ARM64 macOS jobs also passed. [Implementation CI run](https://github.com/mahboobmonnamd/system-setup/actions/runs/47271995445) Recovery tooling on macOS 27 emitted deprecation notices for hdiutil; the commands completed. Disk-image tool compatibility belongs in qualification when updating macOS.

The cold VM recovery test stopped and detached the image, created a separate APFS clone, compared the complete sparseimage files with `cmp`, moved the original aside, and started the copy at the same path. The restored guest passed qualification. Its Git database, unpublished commit, stash, dirty file, untracked file, ignored file and reclaimed cache state were verified before stopping and detaching it. This test used the same Mac and account path; cross-machine restoration and external media failure remain operator gates.

### Remaining acceptance on the owner's systems

- Restore real irreplaceable files and app/database state from the owner's encrypted external backup. An accessible backup timestamp or a successful synthetic fixture cannot establish recovery of those data.
- Issue and revoke a dedicated model credential and private-repository token. Verify a real model response, allowed branch push, denied access to an unrelated repository and normal provider billing/usage. No personal token was copied into the test VM.
- Run required Xcode, macOS UI/device, SSH or organization-specific VPN workflows on their appropriate trusted or isolated infrastructure. Sensitive services using publicly routed IPv4 require an external access policy. Guest source can leave over allowed HTTPS or DNS.
- One guest account is one trust domain. Use independent environments for mutually untrusted projects. macOS permissions, personal software, OS growth/snapshots, terminal integrations, hardware failure and future upstream changes remain outside the guest disk and firewall controls.

### PR #13 reassessment

The independently reported `parallel_workspaces()` defects at `d1b095e` were reproducible: the source path did not exist, IDs collided across runs, and the assertion expected a file to remain unchanged after each task appended to it. CI only syntax-checked the live runner. The source now creates a temporary Git repository, uses per-run IDs, checks each task-specific result in its own checkout, and releases task caches after success. The fixture and live guest workload both start two independent tasks behind a barrier. Each task switches to its own branch, edits a Python package and its unit test, compiles the project, runs its test suite, and checks the patch; separate task cache paths keep bytecode out of source. The fixture verifies isolated content and an unchanged source repository. Hosted CI executes this parallel acceptance explicitly; the full live Lima runner is syntax-checked in CI and remains a local guest acceptance because the hosted runner does not meet its managed VM resource and storage requirements. `bash -e` propagates live command failures. `devctl status` emits stopped state once.

The status path now captures both guest output streams, accepts only five decimal byte counts, and runs a fixed Python collector that captures `du` diagnostics. Values below one GiB are shown in MiB so small retained checkouts remain visible. This prevents guest-controlled filenames, command diagnostics, and large-number formatting from becoming terminal output or malformed host-side parsing.

The reassessment does **not** close every daily-driver gap. `docs/isolated-development.md` records the remaining limits: Claude Code is not provisioned inside the guest; cmux and Herdr are installed but repository Herdr restore, notification, and plugin behavior are not accepted; checkout retirement remains a manual archive-and-verify operation; and broad historical app manifests remain available through explicitly opt-in legacy targets. Resource selection and migration are now supported through three bounded profiles, using Lima's maintained edit interface. The default host bundle remains limited to Lima, cmux, and Herdr.

The real guest profile and disk-growth qualification described above passed on 2026-12-04 at the prior reviewed head. On the current head, the full live acceptance passed host isolation, rootless Podman, guest resource limits, a leased C build, two synchronized Python project build/test tasks, stop/start persistence and released-cache cleanup. Each parallel task used an independent checkout, branch and bytecode cache; both suites passed, and the source repository remained unchanged. The guest was stopped afterward. Status showed one stopped-state line, a 48 GiB image allocation envelope and 149.2 GiB host-available capacity. The migration interruption/retry path is covered by an executable host fixture that simulates a failed Lima edit and verifies admission stays blocked until retry; an actual power-loss injection was not performed. All 40 local tests passed, including that recovery fixture and the executable concurrency scenario. Hosted CI for the pushed exact head and independent exact-head review remain separate completion gates. These results establish implementation behavior on this test machine only. They do not satisfy the owner's encrypted external backup restore, credentialed provider workflow, or explicit Mac erase/reset approval gates above.
