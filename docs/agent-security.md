# Agent workstation migration (draft)
 
Keep macOS trusted, run autonomous tools as the guest agent user. Do not run
Claude/Codex as the Lima provisioning user (which can have sudo). Install
agents and project runtimes in the guest explicitly; authenticate using only
repository-scoped credentials. No host mounts, SSH forwarding, production
tokens, or host Docker socket. Do not grant the agent Docker group membership:
that is effectively guest root. Rootless Docker or a separate build VM is a
follow-up. A shared guest is not a project boundary; use separate VMs for work,
personal, and untrusted projects. Network egress and host/LAN restrictions
remain unimplemented: do not treat the guest as safe for untrusted code yet.

## Start and inspect
Run `bash scripts/devctl.sh up`, then `bash scripts/devctl.sh shell`.
From the agent shell check `id`, `sudo -n true` (must fail), `mount`,
`env` (no inherited secrets), and absence of host SSH keys and Docker socket.
Verify host/LAN access and port forwarding explicitly before using real credentials.
Guest disk 200 GiB, 4 CPU, 8 GiB are provisional and need host capacity testing.
Maintain 150 GB host free space; monitor via devctl status. No automatic cleanup.

## Worktree lifecycle
Use /workspace/repositories/<repo> for clones, /workspace/worktrees/<repo>/<task>
for worktrees; use task-specific CARGO_TARGET_DIR under /workspace/builds.
Use git worktree add/list/remove; never force removal. Before cleanup verify
no active processes, no dirty/untracked files, no unpushed commits, no detached
HEAD or local-only stash, and merged PR status. Automatic cleanup and quotas
are follow-ups, not implemented by this PR.

## Before reset
Stop agents; create encrypted external backup and test restore; inventory all
repos/worktrees (including outside ~/Developer), stashes, untracked files,
databases, Docker volumes and personal files. Verify pushes and rotate exposed
credentials as appropriate. Do not erase until recovery and the VM acceptance
tests pass. Do not restore old shell history or copy host credentials blindly.

## Remaining acceptance
Test Lima template resolution, mounts and forwarding on actual macOS, agent
installation/login, cmux/Herdr remote integrations, scoped Git pushes, builds,
network restrictions, host disk behavior, safe worktree cleanup, and existing
OrbStack/Colima responsibilities. This is a draft configuration, not a
qualified security boundary. Keep OrbStack until its referenced platform
commitment is reviewed. Optional apps are not installed automatically.
