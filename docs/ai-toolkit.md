# AI development toolkit

Lima provisioning installs uv, Serena and Graphify and seeds the free OpenAI Docs
MCP entry for Claude and Codex. No separate clone of system-setup inside Linux,
manual package installation, custom skills, paid services or background indexers
are needed. The Mac remains agent-free.

## Install or update

From the Mac's system-setup checkout:

```sh
git pull --ff-only
devup
devshell
```

The existing lifecycle lock refuses updates while managed guest sessions are
active. Finish and close active agent sessions, including detached Herdr panes,
and close their host sessions before retrying. The host lock does not detect
every detached guest process. No forced stop, VM reset or source checkout migration
is needed.
Existing MCP entries are preserved. The documentation entry is seeded once per
client so a deliberate later removal remains respected.

Check the installed tools from the Mac with `make ai-toolkit` (or
`make ai-toolkit ARGS=status`); this queries the ready guest through devctl.
Inside Linux use `ai-toolkit status`. If you deliberately use native Mac agents,
`make ai-toolkit AI_TOOLKIT_NATIVE=1 ARGS=status` checks that environment instead.
Native setup remains optional and explicit; it is not part of guest provisioning.

## Documentation

OpenAI Docs MCP is free, read-only and useful for OpenAI development.
Only use external documentation services where permitted by your employer.
Do not send secrets or private source in queries. Use official documentation
directly when connectivity or policy blocks a server. Remove the entry with
`claude mcp remove --scope user openaiDeveloperDocs` or
`codex mcp remove openaiDeveloperDocs` if not needed.

## Code intelligence (opt-in activation)

Serena and Graphify are installed as the unprivileged guest user via uv,
with exact package versions in the provisioning script; transitive
dependencies are resolved by uv. Only their free local open-source features
are included. Existing Claude/Codex subscriptions and model usage are separate.
No automatic analysis or indexing occurs.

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
Use the upstream CLI help and inspect release documentation before enabling integration. Prefer Serena's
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
