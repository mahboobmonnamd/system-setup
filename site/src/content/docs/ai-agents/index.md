---
title: "AI agents"
description: "Use coding assistants in an appropriate environment."
sidebar:
  order: 1
---

AI agents are optional, and their setup is separate from ordinary Mac development.

| Your situation | Recommended mode |
|---|---|
| Approved local Linux workloads | [Isolated guest](../development/lima/) |
| Employer-managed cloud/devbox | [Development mode decision](../reference/full/development-modes/) |
| Local VMs prohibited | Approved remote or human-supervised sandboxed host only |
| Agents not allowed | Native human development |

Sandboxed host agents are not equivalent to the isolated guest. The documented host sandbox is conditional, has weaker confidentiality and must not be used unattended. Read the [environment and security decision](../reference/full/development-modes/) before using it. No personal account or employer credentials should cross trust boundaries.

- [Claude Code](claude/)
- [Codex](codex/)
- [Clones and worktrees](workspaces/)
- [Sessions and remote control](sessions/)
- [Guest agent capabilities](capabilities/)
- [Optional AI toolkit](toolkit/)

Use standard agent permissions, review the diff and run project tests. A shared guest is one trust domain, not independent isolation for each task.
