---
title: "Remote development"
description: "Choose an approved remote environment where local work is unsuitable."
sidebar:
  order: 7
---

Remote options include an approved employer devbox, Codespaces, cloud agents and remote CI. They are documented options, not environments automatically provisioned by system-setup.

Use remote development for private network requirements, builds too heavy for the Mac, architectures unavailable locally, or work requiring an isolated trust domain. Follow the provider and employer's access policy.

Do not transfer Mac keys or personal credentials into remote environments. Use scoped, appropriate credentials, keep source in approved locations and review changes before merging or deploying.

Claude cloud sessions and local Remote Control are distinct features. Cloud workloads run remotely; Remote Control steers an existing local agent session. See the [Claude cloud operating guide](../../reference/full/agent-workflow/#claude-cloud) for the documented workflow and the [mode selection decision](../../reference/full/development-modes/) for constraints.

If IT disallows agents, use native Mac development without agents.
