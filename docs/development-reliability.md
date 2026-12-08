# Development reliability qualification (PR #22)

Use a disposable Apple Silicon Lima guest and synthetic project/credentials only. Record the exact commit, macOS/Lima/cmux/Herdr/provider versions, command results, and redacted evidence. Do not stop or upgrade the owner's guest. The Linux fixtures do not qualify an Apple Silicon VM or either provider's real client.

| ID | Measurable acceptance check |
|---|---|
| R01 | While two leased agents run in detached guest Herdr sessions, record their PIDs, worktree paths and branches. On the Mac update/relaunch only the monitor and reload only Mac configuration. Confirm all PIDs, checkout state and sessions are unchanged; compare the guest admission stamp. Change only docs and repeat the readiness check. Change a compatible asset, confirm pending status, then refresh when idle without running full provisioning. Check `devctl sizing` before and after an explicitly stopped resize. Verify in-guest CPU, RAM and disk allocation after the next explicit start and verify that disk shrink and resizing a running VM are refused. |
| R02 | With each of an attached shell, detached agent, surviving scope, provider daemon and rootless workload, attempt ordinary stop and provisioning. Verify refusal and unchanged PIDs/stamp. Race `ws run` against maintenance: only one should acquire admission. Interrupt full provisioning in the disposable guest and verify no command is admitted until a successful retry. Allow completed fixture container services time to tear down, then require actual idle admission; verify a genuine root-managed systemd 255 PAM session helper does not count as a workload, but unverified helpers do. Never use --force to pass this check. |
| R03 | On an already stamped disposable guest, change only a compatible asset. Reconnect using both `devshell` and `devctl reconnect`; confirm pending notice, unchanged PIDs and unchanged stamp. Change a security asset and verify it cannot reconnect. With the detached workload still running, verify `devctl recover` lists it without admitting a session or changing the stamp. Explicitly request SIGTERM using its exact target and `--confirm`; verify its cleanup handler runs, stale targets are refused, and unconfirmed bulk recovery refuses. Launch multiple detached fixtures and verify `devctl recover --all --confirm` requests shutdown of the eligible snapshot and reports idle; verify each cleanup handler runs, the stamp is unchanged, and normal admission remains refused until a successful idle `devctl up`. |
| R04 | Create one linked task and one independent clone, each with a local commit, dirty/ignored files and an exited agent. Release and clean both. Reopen with `ws reopen TASK`; verify files, refs and history stay intact and no process starts. Verify a second leased writer is refused even if a task scope outlived its first lease. |
| R05 | Start both providers in separate named Herdr sessions and detach. Use `ws sessions`, `hr` and `ha NAME` to verify the exact checkout, Herdr pane and provider IDs that were reported. Verify unavailable metadata is shown as unknown, not guessed. Observe that a running server does not establish client attachment. |
| R06 | Exit the providers gracefully, save both conversation IDs, and check the effective Herdr `resume_agents_on_restore = false`. Stop the disposable guest only when idle; restart. Recover the layout and intentionally resume each provider by ID in its original checkout. Verify no live PID or pre-restart prompt was automatically resumed. |
| R07 | On the Mac identify the installed monitor, its filtering/freshness behavior and cmux version. Use the non-starting `devctl metrics` transport for aggregate metrics. Select exact Herdr terminal IDs in two named sessions and confirm they connect to the correct agent; repeat with compatible pending updates and verify the security-critical refusal. When IDs are unavailable verify the attach-only Herdr picker or plain-shell fallback. Prove it never starts a stopped guest and never takes over another client. |
| R08 | On the Mac record `cmux --version` and confirm its AppleScript terminal identities (`sdef /Applications/cmux.app`). In a normal devshell followed by full-screen Herdr, in the new ordinary Herdr browser action, and in a direct agent connection use ordinary Cmd+V for both text and a recognizable PNG screenshot. Confirm text/UTF-8/control bytes, terminal resize, detach/reconnect, screenshot image recognition by both Claude and Codex, and no Mac-only path or auto-submit. Change surface focus/clipboard during transfer and verify refusal, and paste a stale/unsafe file path; ensure no unrelated host data is imported. Verify guest output cannot trigger an import, security-pending guest admission is refused, and the legacy out-of-band shortcut refuses full-screen Herdr and ordinary guest shells. Verify subsequent local pane-navigation keys follow the in-band screenshot; an independent client changing the inner selection is not an atomic target guarantee. Nested Mac multiplexers do not enable the relay. No new permission or keyboard shortcut; manual import remains a fallback. |
| R09 | Make staged, unstaged, untracked and ignored changes in two linked worktrees; stash distinct files and keep unpublished branches. Archive and restore into a different root while the original remains present. Compare Git status, refs, reflogs, stash, staged blobs and original metadata; run fsck. Verify busy and external repositories, path escapes and invalid archive checksums are refused. |
| R10 | Run `python3 -B -m unittest discover -s tests`, `shellcheck vm/*.sh scripts/*.sh`, and `python3 tests/live_vm.py --disposable --home DIR` with a fresh empty mode-0700 directory under `/private/tmp`. Record independent findings against the exact tested commit. Do not mark a row passed from code inspection. |

Rollback: keep the original guest and checkout paths, verify archived work in a separate destination, then revert any host-only update independently. To roll back guest assets, use the reviewed prior source in an idle maintenance window and run the normal qualification; do not edit readiness stamps or force-stop running work to roll back. See [guest workspace commands](guest-workspace.md).

If the disposable runner prints all initial build PASS lines but fails **before its first normal stop**, preserve its exact home and `live-smoke-...` task ID. After resolving the reported blockers, explicitly resume that pre-reboot fixture rather than repeating downloads and builds:

```sh
python3 tests/live_vm.py --disposable --home DISPOSABLE_HOME --resume-after-builds LIVE_SMOKE_TASK
```

This validates the existing owned private fixture directory and its synthetic checkout/cache before proceeding. It does not accept your real home, skip later acceptance checks, force-stop unknown processes, or treat earlier console output as independently verified by the resumed runner. Record the original PASS output alongside the resumed results. Use a fresh empty home for a full qualification from scratch.

## Recorded live evidence — 2026-12-08

The operator ran a disposable Apple Silicon Lima guest, not the everyday development guest. The initial build phase ran at `c5cd1f8`; the same fixture was explicitly resumed at `15a4912`. The reported results were:

| Area | Reported result |
|---|---|
| Guest admission, PNG import, argv/environment and byte streams | PASS |
| CPU, RAM, disk, host loopback/listener isolation | PASS |
| Rootless Podman, concurrent leased tasks, C build | PASS |
| Compose services, published port, volume, DNS, AMD64/ARM64 build/publish/run | PASS |
| Normal stop/start, persistence, stopped resize and released cache cleanup | PASS |
| Both archives refuse a detached writer without stopping it | PASS |
| Linked archive-all, separate restore/repair and in-guest restore | PASS |
| Pending security update, individual/bulk recovery and graceful shutdown, then normal provisioning | PASS |
| Guest tool acceptance (including headless Chrome and Codex app-server) | Guest acceptance passed |
| Scoped Codex acceptance probe cleanup, followed by idle recovery inventory | PASS (operator rerun after scoped cleanup fix) |
| Resized resource check | 3 CPUs, 3 GiB RAM, 34 GiB disk |

The initial normal stop exposed an idle systemd PAM helper; the resumed run succeeded with the narrowly verified helper classification, without forcing shutdown. The acceptance follow-up revealed an additional Codex child left by the synthetic daemon probe after daemon stop. The probe now runs in a dedicated temporary user service with bounded cleanup of its own descendants, without changing maintenance admission. On the Mac, the operator subsequently requested SIGTERM for the previously identified disposable Codex child and repeated acceptance after the scoped cleanup fix (introduced at `8085f34`). The new daemon start/stop probe succeeded, acceptance printed `Guest acceptance passed`, and the follow-up recovery inventory printed `No blocking guest workloads found.` This establishes the reported live cleanup result; the pasted rerun output does not contain a Git SHA. Headless Chrome D-Bus, the mise update notice and the expected translated-architecture warning did not fail acceptance. No additional process needed termination.

These are operator-reported **split-run results**, not a fresh run of the latest revision. The operator also reported basic image paste working. Matching Ubuntu/macOS/fresh-install CI passed at `15a4912`. Real provider-specific paste and rejection cases (R08), conversation recovery and metadata (R05–R06), monitor navigation (R07), and host-only updates while agents run (R01) still need separately recorded evidence. Formal GitHub review remains necessary.

## Run a fresh disposable VM qualification

On an Apple Silicon Mac, from the repository checkout, with sufficient free disk space:

```sh
TEST_HOME=$(mktemp -d /private/tmp/devbox-pr22.XXXXXX)
printf 'Disposable home: %s\n' "$TEST_HOME"
python3 tests/live_vm.py --disposable --home "$TEST_HOME"
```

Save the printed private directory and synthetic task ID for a possible explicit resume. The runner exercises a separate guest, never the owner's normal `~/.devbox`. Keep synthetic credentials and project data separate from personal work.

## Inspect and requalify an existing disposable guest

Do this in the same Mac repository checkout. Set `TEST_HOME` to the **exact existing disposable directory printed by the runner** (not the example filename below and never your real home).

```sh
TEST_HOME=/private/tmp/devbox-pr22.EXAMPLE
testdev() {
  local fixture shim
  : "${TEST_HOME:?Set TEST_HOME to the existing disposable directory}"
  fixture=$(python3 -B -c 'import sys; sys.path.insert(0, "tests"); from live_vm import disposable_home; print(disposable_home(sys.argv[1], resume=True))' "$TEST_HOME") || return
  shim=$(python3 -B -c 'import sys; sys.path.insert(0, "tests"); from live_vm import SHIM; print(SHIM)') || return
  /usr/bin/python3 -I -c "$shim" "$fixture" "$PWD/scripts/devctl" "$@"
}
testdev status
testdev qualify
testdev sizing
sleep 30
testdev recover
```

Expect a running, ready guest, `Guest acceptance passed`, the expected allocation and no blocking guest workloads once test processes exit. Inspect unexpected PIDs before stopping. If an identified disposable probe remains, and its exact recovery target is still present, use `testdev recover --terminate TARGET --confirm` only for that test process; it requests SIGTERM rather than a forced kill. Recheck `testdev recover` before a normal `testdev stop`. Do not use regular `devctl recover` or `devctl stop` for this fixture, and do not use the disposable wrapper to import personal credentials. See [ws command reference](ws.md) for workspace-specific lifecycle operations.
