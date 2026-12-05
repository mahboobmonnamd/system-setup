# Optional AI development toolkit

The normal host and guest setup remains unchanged. Use native agents, Git, ripgrep,
and language servers first. No custom skills, global project memory, background
indexers, plugins or additional credentials are installed automatically.

Run these commands from a checkout of system-setup on the machine where the agent
runs (Mac in native mode, Linux in guest mode). On the guest, clone this public
repository under ~/Developer if needed; do not mount the Mac checkout.

## Documentation (optional global user configuration)

Only enable external documentation services when permitted by your employer.
Queries are sent to the respective external service. Do not include secrets or
private source in queries. These commands use the native client configuration
commands and preserve existing named entries. They do not change sandbox or network
settings. Restart the client after adding a server.

```sh
make ai-toolkit ARGS='docs claude openai'
make ai-toolkit ARGS='docs codex openai'
make ai-toolkit ARGS=status
```

OpenAI Docs MCP is a free, read-only documentation service, useful for OpenAI
development. It does not require a paid OpenAI API account. Use official library
documentation directly for other libraries. Use official documentation directly if connectivity or policy blocks
a server. Remove a user-level entry you added with that client's native MCP
remove command (Claude: `claude mcp remove --scope user NAME`; Codex:
`codex mcp remove NAME`).

## Code intelligence (opt-in pilot)

Use [Serena](https://github.com/oraios/serena) for semantic navigation and
[Graphify](https://github.com/Graphify-Labs/graphify) for code/document relationships.
Review the exact upstream release before installing; substitute its numeric
version below. Install outside a task lease so the tool environment is not a
task-owned cache. Requires uv (already part of make dev on Mac; on Linux install
via your approved package/runtime manager). The package version is explicit;
transitive dependencies are resolved by uv. No agent skills are installed by setup.

```sh
make ai-toolkit ARGS='install serena VERSION'
make ai-toolkit ARGS='install graphify VERSION'
```

The official packages are serena-agent and graphifyy. Use only their free local
open-source features; no paid editions, hosted graph services, API keys, paid
model APIs, or subscriptions are required by this toolkit. Existing agent
subscriptions and model usage are separate.
Installation alone does not register either tool. Inside the intended checkout,
after reviewing the installed version's help, enable Serena for Claude locally:

```sh
claude mcp add --scope local serena -- serena start-mcp-server --context=claude-code --project-from-cwd
```

For Codex, the native MCP registry is user-level; only add a cwd-relative server
if you want it available in every checkout, and verify the active project each time:

```sh
codex mcp add serena -- serena start-mcp-server --context=codex --project-from-cwd
```

Do not add either command over an existing entry. Graphify integration is a
separate, explicit choice: if you want its upstream skill (not a custom skill),
review it and run `graphify install --project --platform codex` (or
`--platform claude`) from the intended task checkout, then use `/graphify .`.
Check generated files and permissions before accepting them; don't enable an
automatic refresh hook during the pilot. Alternatively inspect `graphify --help`
for standalone commands supported by that release.
 Use the upstream CLI help
and inspect release documentation before enabling integration. Prefer Serena's
project-from-cwd mode and project/task-scoped settings; never activate an unrelated
checkout. Graphify's optional upstream skill is not installed automatically.
For Rust, use the project's pinned rust-analyzer toolchain; for TypeScript,
use the project's chosen language server. Avoid a global language runtime version
that overrides project pins.

## Guest workflow

```sh
ws run feature-one -- bash
git rev-parse --show-toplevel
git rev-parse HEAD
```

Run the chosen analysis tool in this checkout. Keep generated indexes within this
checkout (locally ignored, not committed) or its task cache if the tool supports an
explicit cache path. Never put them in the registered shared Git directory.
Refresh/rebuild after switching commits, branches or changing source. Do not run
a background indexer outside the lease. A finished task's cache may be deleted;
checkout-local output survives cleanup and must be removed separately if no longer
needed. The workspace is not a security boundary between tasks: they share a user,
network and VM resources. Agent settings are user-level; do not register global
memory or absolute project paths in those settings.

Use Git and tests as the source of truth. Compare baseline vs Serena vs Graphify
on the same commit and model: accuracy, missed references, time, tokens, RAM and
disk. Do not adopt both by default without a measured benefit.

Memory MCP can be evaluated separately with a dedicated per-project file, not a
shared knowledge graph across repositories. GitHub CLI remains the default for
repository operations. No new GitHub MCP permissions or browser automation are
needed for this toolkit.

## References

- [OpenAI Docs MCP](https://developers.openai.com/learn/docs-mcp)
- [Serena](https://github.com/oraios/serena)
- [Graphify](https://github.com/Graphify-Labs/graphify)
