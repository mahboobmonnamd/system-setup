# Optional MCP tools

System Setup does not enable global MCP servers by default. An MCP server is useful when an agent repeatedly needs a capability that the repository and existing CLI tools do not already provide. Install only the server for that job, inside the guest or project that needs it.

| Need | Start with | Add MCP if… |
|---|---|---|
| Durable project conventions and decisions | `AGENTS.md`, README and reviewed decision notes | You need searchable, cross-session relationships that are not suitable for committing. |
| Issues, PRs and CI | Existing `gh` and Git | You need richer issue/PR interaction; use narrowly scoped repository access. |
| Browser regression tests | Project-pinned Playwright CLI and checked-in tests | Interactive UI exploration or browser inspection is a frequent task. Use a disposable browser profile. |
| Private team documents | An approved, read-only connector | The material is repeatedly needed and cannot be kept in the project repository. |

## Memory MCP

If your old server was [the MCP reference Memory server](https://github.com/modelcontextprotocol/servers/tree/main/src/memory), it is a small, local knowledge graph, not a backup or a way to resume Claude or Codex conversations. Try it on one project first. Run a reviewed, pinned version over local stdio, with a private `MEMORY_FILE_PATH` outside the checkout, package manager caches, and disposable workspace caches. Keep unrelated projects in separate files. Do not enable automatic transcript ingestion, or store tokens, secrets or customer data. Review what was stored before reusing or backing it up.

For an existing graph, first identify the exact server, version and graph file from the old configuration. Back up that file privately before changing paths or versions. A different server or an empty new memory file does not restore old memories. Keep this opt-in; shared repository instructions remain the source of truth.
[AI toolkit](ai-toolkit.md#memory-mcp) installs and registers it with one file per repository.
