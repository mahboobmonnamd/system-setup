---
title: "Development"
description: "Choose the environment that fits the work."
sidebar:
  order: 1
---

| Environment | When to use |
|---|---|
| [Native Mac](native/) | **Default for people:** native tools, VPN, approved corporate resources, iOS/macOS |
| [Isolated Linux](lima/) | **Optional:** Linux builds and agents when local VMs are permitted |
| [Desktop OS testing](../reference/full/desktop-vms/) | **Optional:** GUI, installer and virtual GPU tests with UTM |
| Sandboxed host | Conditional approved agent use; weaker isolation, supervised only |
| [Remote (documented option)](../reference/full/development-modes/) | Employer-managed environments, cloud agents, heavy or architecture-specific builds |

The Mac and Linux guest do not share source directories or credentials. Remote and sandboxed support is documented rather than equivalent to managed Lima automation.

## Common development tasks

- [Language runtimes](runtimes/): use reviewed project toolchain versions.
- [Containers and Kubernetes](containers/): choose the correct host or guest engine.
- [Git worktrees](git-worktrees/): separate concurrent work.
- [AI agents](../ai-agents/): choose an appropriate execution environment.

See the [architecture decision and comparisons](../reference/full/development-modes/) for capability, employer policy and isolation limits.
