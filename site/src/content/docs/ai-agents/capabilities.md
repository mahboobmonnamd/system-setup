---
title: "Guest agent capabilities"
description: "Check that Claude Code and Codex can perform the same approved development tasks."
sidebar:
  order: 7
---

The Lima VM and the agent application's sandbox are separate boundaries. The guest account is unprivileged; the Mac filesystem, private networks, root administration and host credentials remain outside its authority.

| Capability | Expected behavior in the guest |
|---|---|
| Work on project files | Inside the intended checkout, subject to the agent's permissions |
| Git and GitHub | Authorized repository; permitted network access |
| Build and test | Within the intended task, with its resource limits |
| Herdr | Inspect the intended guest session; operator approves and opens a new pane for delegation |

Claude Code and Codex enforce their own permission policies. A passing check in one does not prove the other can perform the same action.

## Check actual sessions

After updating and qualifying the guest, open the intended Herdr session from a plain Mac terminal. In Linux, run:

```sh
agent-capabilities OWNER/REPO
```

Use an authorized GitHub repository. Run the same command as a harmless shell request from a fresh Claude Code session and a fresh Codex session in that guest. Compare the three reports. The command checks tool availability, Git and GitHub CLI read connectivity, Herdr server status and pane listing. It prints only PASS/FAIL labels, never credentials or pane output. It does not mutate repositories or terminal sessions.

For an offline tool inventory, use `agent-capabilities --local`. That does not test network access or the Herdr socket.

If the ordinary guest shell passes but an agent fails, inspect the agent's effective permission mode and request approval for the relevant operations through its normal permission interface. A provider's sandbox denial is not proof that the Lima firewall is broken. Do not disable the firewall, change administrator permissions or restart unrelated sessions to fix a denial.

## Delegate a development task

The operator chooses the task, repository and provider. In a new guest Herdr pane, use the [managed workspace workflow](../workspaces/) to launch the other agent in its own checkout. A terminal control socket can affect other running tasks; do not give agents unrestricted authority to control arbitrary panes or submit prompts to them.

A read-only capability report is not proof that delegation works end to end. Verify the intended new pane starts the selected provider, reports its own checkout, performs an approved harmless task, and can be left running while other panes stay intact. Record each provider's result separately. Do not use the owner's active sessions for automated qualification.

The guest-only Codex network default is described in the [Codex guide](../codex/). Native Mac agent policies are unchanged. See the [full guest security contract](../../reference/full/guest-contract/).
