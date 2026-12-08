# DevMonitor (optional, macOS 13+)

A menu-bar item and small desktop widget for Claude Code and Codex limits, today's observed tokens and a Linux VM summary. Development setup does not need it. There is no Windows version.

## Install

From this repository on the Mac, with the Xcode Command Line Tools:

```sh
make vm MONITOR=1                     # optional: install Lima and DevMonitor together
# Or, for an independent host-only install/update:
make monitor                          # or desktop/macos/install.sh --mac-only
open ~/Applications/DevMonitor.app
```

Neither install command starts the guest. Quit an existing DevMonitor before updating it, then open the new app. Allow notifications when asked. Rerun the script after updating the repository, and again if you move it: the app remembers where `scripts/devctl` is. Installing or restarting this app never updates a guest. If metrics report a pending guest update, run `devctl up` later during idle maintenance. `--uninstall` removes the app. To start it at login, add it under System Settings → General → Login Items.

## Use

Drag the widget where you want it. The menu-bar item shows the lowest remainder per provider seen in the last 30 minutes (otherwise a dash) and the number of active VM workspaces (`VM –` when the VM cannot be read), and its menu has details, Refresh Now, Hide/Show Widget and Keep Widget on Top.

- Labeled bars show five-hour and weekly allowance remaining, with reset times and data source. Faded bars are stale; unknown is not zero.
- "Last refreshed" is how recently the app read local data (every 60 seconds; `defaults write io.github.system-setup.devmonitor refreshSeconds -int 120`). "Seen … ago" is when the provider's own tool recorded the limit. Only using that tool again makes it newer.
- A provider is hidden until there is a limit or token reading for it.
- **Show VM Task Names** (off by default) lists active tasks in the menu with CPU, memory and run time.
- A notification is sent once per limit window when the remainder reaches 20% and 5%, from a current observation only.

**Choose Linux Agent Terminal…** requests a fresh, bounded inventory of running Herdr agent terminals and displays session, pane and provider. Choose one to open a new Terminal window attached to that exact Herdr terminal ID, without takeover. No titles, working directories or conversation IDs are collected. If direct IDs are unavailable, choose the attach-only Herdr picker or plain shell. macOS may ask for Terminal Automation permission; if denied, use `devctl reconnect --herdr` in a plain terminal. Compatible pending guest updates do not block reconnection; security-critical updates still do. For ordinary Cmd+V screenshots use a normal cmux guest shell or the full-screen Linux Herdr action instead (see the [clipboard workflow](../../README.md#paste-mac-screenshots-into-linux-agents)).

## Terminal monitoring (no desktop app required)

| Where | Command | What it shows |
|---|---|---|
| Mac | `make monitor-status` | Read-only Claude/Codex and VM summary |
| Linux VM | `ws top` | Live workspace resources, CPU, memory and storage |
| Linux VM | `ws top --once` | One resource report |
| Linux VM | `ws metrics` | Guest metrics as JSON |
| Mac | `scripts/devctl metrics` | Guest metrics as JSON, without starting it |

The guest CLI is included with workspace tools during provisioning. For only Mac-side usage, run `python3 -I desktop/macos/status.py --mac-only`. Add `--json` for JSON. Terminal reports do not send notifications or change the widget's stored alert state.

## Claude limits

Claude Code reports subscription limits only to its status line command. The installer sets one in `~/.claude/settings.json` if you have none, and `--uninstall` removes it. A status line of your own is kept; to record limits from it, pipe its input to:

```sh
/usr/bin/python3 -I ~/Applications/DevMonitor.app/Contents/Resources/devmon.py statusline --quiet
```

Inside the VM, provisioning does the same with `ws statusline`; see the [workspace guide](../../docs/guest-workspace.md#provider-usage). Codex needs no setup.

## What crosses from the VM

Every refresh, the Mac runs `scripts/devctl metrics`. It starts nothing, sends no credential and runs the root-owned `guest-workspace metrics` as the unprivileged guest account. The Mac rebuilds the reply from known numeric fields: provider percentages, reset and observation times, token totals, VM load and workspace counts. No paths, prompts, source or credentials are accepted, and no names unless you turn on Show VM Task Names: then active task names (letters, digits, `.`, `_`, `-`) cross too. They are displayed, not stored. The app keeps the last reply and sent alerts in `~/Library/Application Support/DevMonitor/state.json`.

Limits from the Mac and the VM are combined by taking the newest observation, which assumes both are signed in to the same account. Token totals are added. A VM reading is only as trustworthy as the VM: anything running there can write the files it is read from. The menu says which machine each limit came from. The last VM reading is kept while the VM is stopped, for at most eight days.
