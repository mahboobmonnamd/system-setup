# AI development toolkit

The next explicit Lima provisioning installs checksum-pinned uv and the pinned
free local packages Serena (2.1.0) and Graphify (0.9.126), as the guest user.
No automatic indexing, custom skills, external MCP registration, or background
services are enabled. The Mac remains independent.

## Install and check

Once current development sessions are finished, on the Mac:

```sh
git pull --ff-only
devctl status
devctl up
devctl reconnect
```

This changes guest provisioning; keep your current Mac checkout until the idle
maintenance window to preserve your existing reconnect workflow. The normal
maintenance gate refuses active guest writers, agents and host sessions. Do not
force-stop or reset the VM to install these tools.

| Where | Command |
|---|---|
| Mac (inspect running Linux guest) | `make ai-toolkit` |
| Linux | `ai-toolkit status` |
| Mac (native agents, if installed) | `make ai-toolkit AI_TOOLKIT_NATIVE=1` |

Optional package installation failures are reported as warnings in the
provisioning log, without making the development VM unusable. Retry the
individual installation while agents are idle, using the exact version:

```sh
# Inside Linux, outside a task lease
ai-toolkit install serena 2.1.0
ai-toolkit install graphify 0.9.126
```

Mac-native installations remain explicit and optional, using
`make ai-toolkit AI_TOOLKIT_NATIVE=1 ARGS='install serena 2.1.0'`, for example.

## Documentation (optional global user configuration)

Run the following inside Linux (or on the Mac with `make ai-toolkit ARGS=...` to target the running guest). Only enable external documentation services when permitted by your employer.
Queries are sent to the respective external service. Do not include secrets or
private source in queries. These commands use the native client configuration
commands and preserve existing named entries. They do not change sandbox or network
settings. Restart the client after adding a server.

```sh
ai-toolkit docs claude openai
ai-toolkit docs codex openai
ai-toolkit status
```

OpenAI Docs MCP is a free, read-only documentation service, useful for OpenAI
development. It does not require a paid OpenAI API account. Use official library
documentation directly for other libraries. Use official documentation directly if connectivity or policy blocks
a server. Remove a user-level entry you added with that client's native MCP
remove command (Claude: `claude mcp remove --scope user NAME`; Codex:
`codex mcp remove NAME`).

## Code intelligence (opt-in activation)

Use [Serena](https://github.com/oraios/serena) for semantic navigation and
[Graphify](https://github.com/Graphify-Labs/graphify) for code/document relationships.
The pinned packages are installed during explicit maintenance; their transitive
dependencies are resolved by uv. No skills or indexes are installed automatically.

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
