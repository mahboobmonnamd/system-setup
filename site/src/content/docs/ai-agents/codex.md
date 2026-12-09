---
title: "Codex"
description: "Sign in and use Codex inside an approved environment."
sidebar:
  order: 3
---

For the optional Linux guest, start with [Lima setup](../../development/lima/) and qualify it. Follow [credential enrollment](../../reference/full/install/#github-and-agent-sign-in) before launching the agent.

Inside the qualified guest:

```sh
codex login --device-auth
codex login status
codex
```

Complete the browser authentication yourself, then check `/status` and try a harmless request. Never share login codes or tokens.

Normal startup uses the managed shared daemon where supported. The first-login notice about embedded mode is not a requirement to use Google Cloud; complete sign-in and verify normal startup. Do not disable the daemon merely to suppress the onboarding notice.

## Network access in Lima

The provisioned Linux guest supplies a default at `/etc/codex/config.toml`:

```toml
[sandbox_workspace_write]
network_access = true
```

This lets workspace-write commands fetch dependencies and talk to permitted services. The Mac's Codex template still has network access disabled. Existing guest user or project settings take precedence; this does not change sandbox mode or approval policy.

The guest firewall still limits destinations and ports. Permitted network traffic can transmit guest-readable data, so use only scoped credentials and trusted repositories. A conflicting administrator-owned system configuration is preserved and must be reconciled before provisioning.

Update the guest only during idle maintenance, then qualify it before using agents. See the [guest security contract](../../reference/full/guest-contract/).

Open Codex within the intended checkout or use a [managed workspace](../workspaces/). Review changes, project tests and account permissions.

See [session recovery and remote control](../sessions/) and the [full setup instructions](../../reference/full/install/) for pinned-version guidance.

Compare [guest agent capabilities](../capabilities/) in actual sessions if GitHub or Herdr access differs.
