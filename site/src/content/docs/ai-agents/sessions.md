---
title: "Sessions and remote control"
description: "Find or recover your own agent sessions without disrupting development."
sidebar:
  order: 5
---

## Reconnect to a running session

Use a plain Mac cmux tab and an admitted running guest. Inside Linux:

| Command | Purpose |
|---|---|
| `hr` | Pick a Herdr session |
| `hl` | List Herdr servers |
| `ha NAME` | Attach to a named running server |
| `ws sessions` | Find reported session, task and conversation metadata |

Detach with Herdr's Ctrl+B then Q to keep a process running. Closing a Mac terminal is not the same as stopping the guest. A VM restart does not preserve running agent processes.

## Recover a saved conversation

Find the original checkout. If the task is released, reopen it first. Use the provider's native resume picker from that checkout. Confirm effective Herdr settings do not automatically restart agents. See [session recovery](../../reference/full/guest-workspace/#session-recovery) and review command options for your installed versions.

## Remote control

Claude Remote Control and Codex remote-control pairing let you steer eligible existing sessions from a phone, subject to the provider and project policy. The VM must remain running and online; this differs from cloud execution. Setup does not pair your device for you. A paired device can steer the agent, so protect the account and device.

Review the [complete sign-in, remote-control and disable instructions](../../reference/full/install/#remote-control-from-your-phone) before pairing. Do not restart a shared daemon while active work is in progress. Remote-started work may be outside workspace leases.

## Screenshots and clipboard

Use normal Cmd+V in an ordinary Linux Herdr session entered through the plain cmux tab. Paste only intended, non-sensitive screenshots; verify that the agent recognizes the actual screenshot, not just a pathname. Clipboard protections must be qualified before autonomous use.

See the [screenshot transfer and fallback procedure](../../reference/full/install/#paste-mac-screenshots-into-linux-agents), [Herdr shortcuts](../../tools/herdr/) and [clipboard qualification](../../reference/full/workflow-qualification/#clipboard-isolation).
