---
title: "Claude Code"
description: "Sign in and use Claude Code inside an approved environment."
sidebar:
  order: 2
---

For the optional Linux guest, install and qualify it first using [Lima setup](../../development/lima/). Follow [credential enrollment](../../reference/full/install/#github-and-agent-sign-in) before launching the agent.

Inside the qualified guest:

```sh
claude auth login
claude
```

Complete authentication yourself. Never share account codes, tokens or private source in unauthorized contexts.

Confirm a harmless request works and check `/model`. The managed guest defaults to opusplan. Use your approved account, and use separate personal and employer accounts.

Open Claude within the intended project checkout. For parallel tasks use a [separate worktree](../workspaces/). Review project instructions, changes and tests before accepting results.

For cloud work and teleport, see the [full agent workflow](../../reference/full/agent-workflow/#claude-cloud). For steering a running session, see [sessions and remote control](../sessions/).

Compare [guest agent capabilities](../capabilities/) in actual sessions if GitHub or Herdr access differs.
