---
title: "Optional AI toolkit and MCP"
description: "Use code intelligence and documentation tools when they add value."
sidebar:
  order: 6
---

Serena (semantic code navigation) is an optional local tool installed at the next explicit, idle guest provisioning. The MCP reference Memory server is a separate opt-in that keeps one private memory file per Git repository, shared by Claude and Codex. Installation does not automatically register integrations, index projects, install custom skills or start background services.

Check the installed toolkit:

```sh
# Mac: native (default)
make ai-toolkit
# Mac: explicitly inspect the running guest
make ai-toolkit AI_TOOLKIT_LIMA=1
```

```sh
# Linux
ai-toolkit status
```

Native Mac use is the default. Lima use remains explicit. Use the [full toolkit instructions](../../reference/full/ai-toolkit/) for pinned versions, installation, activation, project-local indexes and native use.

Only approve external documentation or MCP services permitted by project and employer policy. Queries can leave your machine; do not include secrets or private source. Review each integration, use the right project checkout and keep indexes separate from other projects.

Run Serena and the memory server only where they help a project, and keep their data per repository. Start the client inside a Git checkout: the memory server refuses to run elsewhere, and `claude mcp get memory` from your home folder shows only `CONNECTION_CLOSED`.

See [optional MCP tools and memory guidance](../../reference/full/mcp/).
