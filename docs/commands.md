# System Setup command reference

Find the command you need, then follow the linked section for the full explanation.

**Mac** commands run in Seyal, Terminal or another terminal on the Mac. **Linux** commands run inside the isolated guest. Replace uppercase placeholders such as TASK, NAME and OWNER with your own values. Check your installed revision before using new commands.

## Herdr & sessions

| Task | Command or key | Where | Details |
|---|---|---|---|
| List named sessions | `hl` | Linux | Find the session that is running |
| Attach to a running session | `ha NAME` | Linux | Use the exact name shown by hl |
| Create a new session | `hn NAME` | Linux | Only when you want a new server |
| Detach without stopping | Ctrl+B, then Q | Herdr | Leave the agent running |
| Herdr help | Ctrl+B, then ? | Herdr | See built-in keys |
| Stop a named session intentionally | `hk NAME` | Linux | **Ends its running panes** |

[Herdr keys and navigation](https://mahboobmonnamd.github.io/system-setup/tools/herdr/) · [Recover a detached session](https://mahboobmonnamd.github.io/system-setup/maintenance/troubleshooting/) · [Resume a saved conversation](https://mahboobmonnamd.github.io/system-setup/maintenance/troubleshooting/)

## Guest work

| Task | Command | Where | Details |
|---|---|---|---|
| Clone a project | `git clone URL ~/Developer/my-project` | Linux | Then run `claude` or `codex` in it |
| Parallel task | `git worktree add worktrees/TASK -b TASK` | Linux | Add `/worktrees/` to `.git/info/exclude` first |
| View resources | `top`, `podman stats`, `df -h` | Linux | Use `btop` on the Mac |
| Copy one file out | `devctl pull-file ABSOLUTE_GUEST_PATH NEW_MAC_FILE` | Mac | Destination must not exist |
| Copy an idle directory out | `devctl pull-dir ABSOLUTE_GUEST_PATH NEW_MAC_TGZ` | Mac | Destination must not exist |

[Agent workflow](agent-workflow.md)

## VM & maintenance

| Task | Command | Where | Details |
|---|---|---|---|
| Inspect guest state | `devctl status` | Mac | Read-only; check before entering |
| Inspect maintenance blockers | `devctl recover` | Mac | Read-only process inventory; does not stop anything |
| Request shutdown of one blocker | `devctl recover --terminate TARGET --confirm` | Mac | Exact target; possible loss of unsaved work |
| Request shutdown of all eligible blockers | `devctl recover --all --confirm` | Mac | One snapshot; rechecks, no force-kill |
| Show supported commands | `devctl --help` | Mac | Commands depend on installed version |
| View provisioning logs | `devctl logs` | Mac | Diagnose a failed update |
| Enter or start a guest | `devshell` | Mac | Use only when ready or when intentionally starting |
| Security qualification | `devqualify` | Mac | Required before enrolling guest credentials |

When a running guest has pending updates or you are unsure of its readiness, **do not use an entry command that may provision it**. Use an existing guest tab. If your version offers `devctl reconnect`, it is the reconnect-only path. Only apply updates or resize during idle maintenance.

[What devctl recover does and why](maintenance-recovery.md) · [Safe reconnect](https://mahboobmonnamd.github.io/system-setup/maintenance/troubleshooting/) · [Maintenance](https://mahboobmonnamd.github.io/system-setup/maintenance/troubleshooting/) · [VM controls and cleanup](operating-guide.md#control-and-cleanup) · [GitHub and agent sign-in](install.md#github-and-agent-sign-in)

## Terminal shortcuts

| Task | Key or command | Where | More keys |
|---|---|---|---|
| Search shell history | Ctrl+R | Shell | [Shell](https://mahboobmonnamd.github.io/system-setup/tools/shell/) |
| Search files | Ctrl+T | Shell | [Shell](https://mahboobmonnamd.github.io/system-setup/tools/shell/) |
| Stop a TCP listener | `kill_port 3000` (or `kill_port -9 3000` to force on Mac) | Shell | [Shell](https://mahboobmonnamd.github.io/system-setup/tools/shell/) |
| Git TUI | `lg` | Shell | [lazygit](https://mahboobmonnamd.github.io/system-setup/tools/lazygit/) |
| Pick Git objects | Ctrl+G then b/h/f/etc. | Mac shell | [fzf-git printable sheet](https://mahboobmonnamd.github.io/system-setup/tools/fzf-git/) |
| File manager | `y` | Linux / optional Mac | [yazi](https://mahboobmonnamd.github.io/system-setup/tools/yazi/) |
| Neovim | `nvim` | Shell | [Neovim](https://mahboobmonnamd.github.io/system-setup/tools/nvim/) |

[All terminal cheat sheets](https://mahboobmonnamd.github.io/system-setup/tools/) · [Git identities](https://mahboobmonnamd.github.io/system-setup/tools/git/) · [Terminal clipboard](operating-guide.md#clipboard-and-image-import)

## Install, update & backup

| Need | Go directly to |
|---|---|
| New Mac | [Installation checklist](install.md) |
| Decide Mac or Linux development | [Development modes](development-modes.md) |
| Optional AI tools and MCP | [AI development toolkit](ai-toolkit.md), [AI video](ai-video.md) |
| Recover files and Git worktrees | [Backup and reset](reset.md#guest-work) |
| Understand the VM security boundary | [Guest security contract](../vm/SPEC.md) |
| Validate a disposable VM | [Reliability checklist and live evidence](development-reliability.md) |
| Review every setting | [Dotfiles](../DOTFILES.md) |

If you are new to the setup, the optional [guided installation](https://mahboobmonnamd.github.io/system-setup/getting-started/install/) and [daily workflow](https://mahboobmonnamd.github.io/system-setup/getting-started/daily/) are still available. Use the full runbooks for any destructive action.

