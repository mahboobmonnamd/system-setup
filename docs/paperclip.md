# Optional Paperclip VM (foreground pilot)

Separate from `devctl`, UTM, containers and native AI. No default target, launch agent,
background server, model download, provider login or agent run. The controller is an
Apple Silicon Mac; install Lima with `make vm` if absent. Uses the existing pinned
Ubuntu Noble ARM64 cloud image and Lima 2.3+ VZ contract; dedicated
`~/.paperclip-lima/paperclip`, 2 vCPU, 4 GiB RAM, 60 GiB sparse virtual disk.
No shared folders, SSH agent, host loopback, host DNS proxy or automatic forwards.
Do not install on an employer-owned machine without permission.

## First install and access

From a trusted system-setup checkout on the intended Mac, with household workloads
idle and adequate SSD space:

```sh
bash scripts/paperclip-vm.sh create    # stopped guest; refuses an existing instance
bash scripts/paperclip-vm.sh start    # boot + first-time guest provisioning
bash scripts/paperclip-vm.sh check
bash scripts/paperclip-vm.sh install  # downloads pinned CLI/tools; no onboarding
bash scripts/paperclip-vm.sh shell
```

First start installs Ubuntu packages using apt, creates a separate password-locked,
non-sudo `paperclip` account, denies direct SSH login for that account and applies
a root-managed nftables default-deny firewall (public IPv4 TCP 80/443, specified
public DNS, DHCP and SSH replies allowed; private/special IPv4 and non-loopback IPv6
denied). Initial package installation occurs before firewall admission; do not enroll
credentials before the firewall and live isolation tests pass. Plain Lima does not
provide automatic port forwarding. NAT alone is not an isolation boundary.
The firewall does not prevent public-internet exfiltration, DNS tunneling or access to
a publicly exposed household endpoint; restrict router access separately.

In the guest shell, run `paperclipai onboard --config "$HOME/.paperclip/instances/default/config.json" --no-install-service` **interactively**.
Choose authenticated/private, loopback binding, embedded PostgreSQL, local storage,
no provider connection, no background service. Do not select LAN, tailnet, public
exposure, or run now. Check the saved config before leaving. Do not import any company
or configure credentials yet. Exit. In separate Mac terminals:

```sh
bash scripts/paperclip-vm.sh serve   # foreground; Ctrl+C when drained
bash scripts/paperclip-vm.sh tunnel # foreground; Ctrl+C closes dashboard access
```

Open http://127.0.0.1:13100. Tunnel is SSH using Lima's generated per-instance
configuration, with explicit Mac loopback forwarding only. Verify authenticated
owner claim, login, logout, unauthenticated API denial, and actual listeners in
guest and host. Claim URL is a secret; replace only its localhost port with 13100
if necessary. Remote access requires a second, separately authenticated SSH tunnel
to the Mac. No WAN port, host LAN bind or SSH agent forwarding.
Ensure guest PostgreSQL is not published. A separate foreground server flock rejects a second invocation through this module. The Paperclip server starts with
`HEARTBEAT_SCHEDULER_ENABLED=false`, explicitly pinned authenticated/private
loopback options and no automatic repair. This disables timer scheduling,
not all possible manual or event-driven runs. Never assume it is a global kill switch.

## Admission and execution limits

- `check` compares effective nft rules to the saved root-owned baseline, current
  firewall file to the reviewed source, and checks guest identity, mounts, CPU count,
  and SSH policy. Template and generated config hashes refuse silent host changes.
  Check the actual memory and disk in `free -h`, `lsblk`; verify port binds,
  private-IP connection failures, and public HTTPS from the unprivileged account.
- No host credentials are imported. Authenticate provider and repository credentials
  manually only after live isolation qualification. Use scoped, expiring repo-only
  credentials; do not mount host sources or re-use interactive agent identity.
- Normal `claude` and `codex` commands resolve to lease wrappers in
  `/home/paperclip/.local/bin`; use those absolute paths in local adapters. Both
  acquire a shared non-blocking flock (exit 75 on contention). Test the second wrapper
  while the other lock is held with a harmless synthetic command. This is a normal
  adapter execution guard, not confinement against a malicious same-user process.
  Do not enable other adapters or direct binaries. Per-agent maxConcurrentRuns=1
  is not a whole-company limit. Keep all agents paused/wakeOnDemand=false/heartbeat
  disabled; enable exactly one only for the separate supervised qualification.
- Explicitly turn off Claude dangerous skip-permissions and Codex dangerous bypass.
  Bubblewrap installed but sandbox functionality must be qualified before use.
  Keep permission policies in place; a VM and task instructions are not a sandbox
  between agents sharing an OS identity.
- Shell and server receive CARGO_BUILD_JOBS=2 and RUST_TEST_THREADS=2; confirm
  adapters preserve these and do not override them. CPU and RAM VM bounds are
  the actual aggregate resource caps; no guarantee all Rust builds fit.
- Before start, install or serve, a host `memory_pressure -Q` heuristic requires
  at least 30% availability. This is not continuous pressure enforcement. Inspect
  memory pressure, swap, disk, responsiveness and running services during work.
  Defer when another heavy workload is running. Do not kill or suspend database
  processes automatically. Stop dispatching, cancel work deliberately, drain and
  stop the server/tunnel before stopping the guest with `paperclip-vm.sh stop`.
  No automatic start/resume/work schedule.

## State, backup and recovery

Embedded PostgreSQL persists in the guest (default
`~/.paperclip/instances/default/db/`); configuration, encryption master key, agent
sessions, Git worktrees and unpublished changes also matter. Do not delete DB files,
reset the VM or rely on Git alone. Before upgrade or erase:
1. Pause all agents; inspect for runs and dirty worktrees, preserve unpublished work.
2. Stop server gracefully, confirm PostgreSQL exited, close tunnel; stop guest and
   verify stopped (`paperclip-vm.sh status`). No archive of live database.
3. From the Mac owner account, on encrypted off-host storage with enough space
   for 60 GiB plus image/config, use `umask 077; tar -C "$HOME" -czf /Volumes/ENCRYPTED/paperclip-cold.tgz .paperclip-lima`.
   Choose a new filename every time. Verify `tar -tzf`, record
   `shasum -a 256` separately and verify; archive contains credentials and private keys.
4. Restore only from trusted verified backup under the same owner and original
   path, never overwrite a guest. Test on an isolated disposable Mac/volume:
   confirm archive members are confined to .paperclip-lima; extract into a private
   temporary directory, inspect; then move directory to the absent original path
   on the test host (Lima absolute paths/keys may require version-specific repair).
   Requalify firewall, login, persisted tasks, Git worktrees, credentials and
   agent-disabled state before enabling any work. If restore fails, preserve archive
   and do not erase original. No tested VM migration or crash recovery is claimed.

Pinned inputs: [Paperclip v2026.1214.0](https://github.com/paperclipai/paperclip/releases/tag/v2026.1214.0),
[Node 24.24.0 official SHA256](https://nodejs.org/en/blog/release/v24.24.0),
Claude Code 2.1.332, Codex 0.174.0 (same versions as existing guest provisioning).
npm resolves transitive dependencies at install; Rustup uses current stable unless
a project pins its toolchain. Review advisories before use; no byte-identical guarantee.
[Tagged CLI](https://github.com/paperclipai/paperclip/blob/v2026.1214.0/cli/src/index.ts),
[server config](https://github.com/paperclipai/paperclip/blob/v2026.1214.0/server/src/config.ts),
[Lima SSH](https://github.com/lima-vm/lima/blob/master/cmd/limactl/show-ssh.go).
