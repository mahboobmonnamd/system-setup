# devctl recover — Recover from blocked maintenance

**Run on the Mac**, from the installed system-setup controller. Start with `devctl recover` (no options); it is an inspection command, not a shutdown command.

## Why it is called recover

The command recovers the ability to perform normal VM maintenance when a guest is still running but its ordinary entry path is unavailable.

For example, a security update is pending. `devctl reconnect` refuses to admit a new shell until the update has been applied, while `devctl up` refuses to update while detached agents, Herdr panes, daemons or other workloads are active. Closing a Mac terminal does not necessarily stop those workloads. This leaves you unable to reconnect to close them, or update the guest safely.

Recovery provides a narrow way to inspect existing workloads and, with explicit confirmation, request their shutdown. It does **not** recover deleted files, restore a backup, resume a conversation, clean workspace caches, restart the VM or apply an update. It addresses the maintenance blocker, not the security update itself.

## Command reference

| Command | What it does |
|---|---|
| `devctl status` | Reports VM state and readiness, including pending updates. |
| `devctl recover` | Lists current maintenance-blocking guest processes without signaling them. |
| `devctl recover --terminate TARGET --confirm` | Requests SIGTERM for one exact eligible process. Does not wait for it to exit or guarantee that it saved work. |
| `devctl recover --all --confirm` | Requests SIGTERM for all eligible blockers in one snapshot, descendants before parents; briefly waits and rechecks. Returns nonzero if blockers remain. |
| `devctl up` | Separately checks normal admission and performs permitted startup/provisioning. |
| `devctl stop` | Separately checks that the guest is idle and shuts it down. |

Termination always requires `--confirm`, meaning you accept possible loss of unsaved work. There is no force-kill option on recovery.

## Understand the output

Illustrative inspection (the token here is not a real target):

```text
PID       ELAPSED(s)  PROCESS  RECOVERY TARGET
1234      114         "codex"  1234:00000000-0000-0000-0000-000000000000:56789
```

- **PID**: guest process ID, not a Mac process.
- **ELAPSED(s)**: seconds since the process started; age does not prove the process is safe to stop.
- **PROCESS**: process name, not the full command line or a provider conversation ID.
- **RECOVERY TARGET**: exact process identity in the form `PID:guest-boot-ID:start-time-in-clock-ticks`. Copy the whole current token, rather than just the PID.

A row marked `(inspect only)` is a blocker that the command cannot signal as the unprivileged agent (for example, a container process running under a subordinate UID). Stop it through its existing controller or session when possible. Recovery never treats an unknown process as idle just to allow an update.

## Safe maintenance workflow

1. Inspect `devctl status` and `devctl recover`. Prefer saving work and gracefully exiting agents, Herdr and background services through existing terminals. Do not stop a workload merely because it appears in the list.
2. If the existing terminal is unavailable and you accept possible loss of unsaved work, request shutdown of a specific identified blocker:

   ```sh
   devctl recover --terminate TARGET --confirm
   devctl recover
   ```

   Replace TARGET with the actual current token. SIGTERM gives the process an opportunity to shut down normally, but does not guarantee it will save work or exit.

3. If you have saved work and intentionally want to stop **all eligible current blockers** at once:

   ```sh
   devctl recover --all --confirm
   ```

   Recovery does not chase newly started or respawned processes, signal inspect-only rows, or escalate to SIGKILL. If cleanup is incomplete, inspect the remaining processes and resolve them through their normal controllers.
4. Once the inventory is clear, close any remaining host clients, then run the intended normal maintenance command:

   ```sh
   devctl up
   ```

   For an intentional shutdown instead, use `devctl stop`. A clear recovery inventory is a point-in-time result, not permission to skip the final idle and lifecycle checks. Do not start new guest work during maintenance.

## Security and limits

The Mac controller uses the existing trusted Lima administrator connection for a fixed workload inspection, not a new interactive guest session. It requires a running managed guest and observes lifecycle locks. The probe uses the same workload classification as the normal idle-maintenance guard, without relying on the guest agent's shell or PATH.

For termination, it validates the boot ID, process start time, current blocker classification and agent ownership, pins the exact process with a Linux process file descriptor and drops to the unprivileged agent identity before sending SIGTERM. This prevents a stale token from accidentally targeting a different process after a reboot or PID reuse. Privileged processes cannot be signaled through recovery.

Recovery does not refresh credentials, modify readiness stamps, weaken firewall or SSH rules, admit an ordinary shell while security updates are pending, or delete source files. It neither starts a stopped guest nor performs provisioning. The ordinary `devctl up` admission/security checks still apply.

## Recovery versus workspace management

| Goal | Command or procedure |
|---|---|
| Maintain the whole guest when blocked | Mac: `devctl recover`, then normal idle maintenance |
| Stop one managed task's leased processes during normal development | Linux: `ws stop TASK` |
| Release a completed task or clean its eligible caches | Linux: `ws finish TASK`, `ws clean` |
| Reattach to a running Herdr session or resume a saved conversation | [Session recovery](guest-workspace.md#session-recovery) |
| Recover files or unpublished Git history | [Backup and restore](reset.md#guest-work) |

See the separate [ws command reference](ws.md) for normal task management, and the [disposable VM reliability guide](development-reliability.md) to test maintenance recovery without touching your everyday development guest.
