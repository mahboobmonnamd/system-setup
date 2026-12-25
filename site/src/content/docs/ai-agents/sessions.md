---
title: "Sessions and remote control"
description: "Find or recover your own agent sessions without disrupting development."
sidebar:
  order: 5
---

## Reconnect to a running session

Use Seyal on the Mac and an admitted running Lima guest. Inside Linux:

| Command | Purpose |
|---|---|
| `hr` | Pick a Herdr session |
| `hl` | List Herdr servers |
| `ha NAME` | Attach to a named running server |

Detach with Herdr's Ctrl+B then Q to keep a process running. Closing a Mac terminal is not the same as stopping the guest. A VM restart does not preserve running agent processes.

## Recover a saved conversation

Find the original checkout. Use the provider's native resume picker from that checkout. Confirm effective Herdr settings do not automatically restart agents. See [maintenance recovery](../../reference/full/maintenance-recovery/) and review command options for your installed versions.

## Remote control

Claude Remote Control and Codex remote-control pairing let you steer eligible existing sessions from a phone, subject to the provider and project policy. Confirmed Personal Mac setup seeds missing remote-control preferences for selected agents; existing choices and Work settings stay unchanged. The Mac or VM must remain running and online; this differs from cloud execution. Setup does not pair your device for you. A paired device can steer the agent, so protect the account and device.

Review the [complete sign-in, remote-control and disable instructions](../../reference/full/install/#remote-control-from-your-phone) before pairing. Do not restart a shared daemon while active work is in progress. Remote-started work may be outside workspace leases.

## Screenshots and clipboard

To send a screenshot, run `devctl paste-image` to explicitly import the Mac clipboard image and provide the printed guest path to the agent. Automatic terminal clipboard relay is not configured.

See the [screenshot transfer and fallback procedure](../../reference/full/install/#import-a-mac-screenshot-into-linux), [Herdr shortcuts](../../tools/herdr/) and [clipboard qualification](../../reference/full/workflow-qualification/#clipboard-isolation).
