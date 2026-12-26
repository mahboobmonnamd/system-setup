# AI development toolkit

The next explicit Lima provisioning installs checksum-pinned uv and the pinned
free local package Serena (2.1.0), as the guest user. The memory MCP is
installed only when you ask for it (see [Memory MCP](#memory-mcp)).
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
| Mac (inspect running Linux guest) | `make ai-toolkit AI_TOOLKIT_LIMA=1` |
| Linux | `ai-toolkit status` |
| Mac (native agents, if installed) | `make ai-toolkit` (default) |

Optional package installation failures are reported as warnings in the
provisioning log, without making the development VM unusable. Retry the
individual installation while agents are idle, using the exact version:

```sh
# Inside Linux
ai-toolkit install serena 2.1.0
```

Mac-native operation is the default; Lima is explicitly selected with `AI_TOOLKIT_LIMA=1`.
The previous `AI_TOOLKIT_NATIVE=1` remains a compatible native alias. Installations remain explicit and optional, using
`make ai-toolkit ARGS='install serena 2.1.0'`, for example.

## Documentation (optional global user configuration)

Run the following inside Linux (or on the Mac with `make ai-toolkit AI_TOOLKIT_LIMA=1 ARGS=...` to target the running guest). Only enable external documentation services when permitted by your employer.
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

Use [Serena](https://github.com/oraios/serena) for semantic navigation. It uses
language servers to find symbols, references and definitions, and edits at the
symbol level, over MCP for both Claude and Codex. Graphify was dropped: it builds
a knowledge graph of code and documents through an agent skill, overlaps with
Serena for code questions, and is not needed for this workflow. If you installed
it earlier, remove it with `uv tool uninstall graphifyy`.

The pinned package is installed during explicit maintenance; its transitive
dependencies are resolved by uv. No skills or indexes are installed automatically.

The official package is serena-agent. Use only its free local
open-source features; no paid editions, hosted graph services, API keys, paid
model APIs, or subscriptions are required by this toolkit. Existing agent
subscriptions and model usage are separate.
Installation alone does not register it. Register it once per client:

```sh
ai-toolkit serena claude   # user level, all projects
ai-toolkit serena codex    # user level, all projects
ai-toolkit serena cursor   # run inside each checkout that Cursor opens
```

On a native Mac, install `uv` first (select Python and uv in `make setup`), then use the same commands
through `make ai-toolkit ARGS='install serena 2.1.0'` and
`ARGS='serena claude'` or `ARGS='serena codex'`. For Cursor, `make` would target
this repository, so run `bash PATH_TO_SYSTEM_SETUP/scripts/ai_toolkit.sh serena cursor`
inside your project. In the guest the command is `ai-toolkit`; it reaches an
existing guest at the next provisioning. Restart the client afterwards.

Registration is **read-only**: symbol overview, definitions, implementations,
references and diagnostics. Serena's edit, shell and memory tools are excluded,
and it uses one tool per operation instead of the Python-running mode. The
settings are written to `~/.serena/contexts/ai-toolkit-readonly.yml`. An existing
`serena` entry is left unchanged; remove it first to replace it. For Cursor the
command writes `.cursor/mcp.json` in the checkout and excludes it from Git.

**Limit:** a checkout's own Serena settings are applied last. Its
`project.yml` or `project.local.yml` (`agent_interface`,
`included_optional_tools`, `fixed_tools`, `added_modes`, `default_modes`) or a
mode file they name can bring back code execution or editing. Review the whole
`.serena/` directory before using Serena in a repository you did not write.

Serena creates `.serena/` in each checkout it opens. On the Mac the tracked
global Git ignore (`make stow`) hides it. Guest provisioning does not install
that file, so in the guest add `.serena/` to `~/.config/git/ignore` yourself.

Claude and Codex serve the checkout the session started in, including a linked
worktree. Subagents share that server, so one working in a different worktree
must use normal search there. Each session starts its own language server, which
costs memory when many run in parallel.

In a monorepo, references work across packages of one language. Serena enables
only the main language of a new checkout; add others (for example `typescript`)
under `language_servers` in its `.serena/project.yml`. It does not link an HTTP
call to its handler. If a session ends moments after its first start in a
checkout, `language_servers` can be saved empty and symbol search stops working:
delete that `.serena/` directory, after checking `memories/`, and start again.
For Rust, use the project's pinned rust-analyzer toolchain; for TypeScript,
use the project's chosen language server. Avoid a global language runtime version
that overrides project pins.

## Guest workflow

```sh
cd ~/Developer/my-project
git rev-parse --show-toplevel
git rev-parse HEAD
```

Run the chosen analysis tool in this checkout. Keep generated indexes within this
checkout (locally ignored, not committed). Refresh/rebuild after switching commits,
branches or changing source. Do not leave a background indexer running after you
finish. Checkouts are not a security boundary: they share a user, network and VM
resources. Agent settings are user-level; do not register a shared
memory store or absolute project paths in those settings. The memory MCP entry
below is the exception that proves the rule: one user-level command that chooses
a separate file for each repository.

Use Git and tests as the source of truth. Compare baseline vs Serena on the same
commit and model (accuracy, missed references, time, tokens) before relying on it.
GitHub CLI remains the default for repository operations.

## Memory MCP

The [MCP reference Memory server](https://github.com/modelcontextprotocol/servers/tree/main/src/memory)
is a small knowledge graph the agent writes to and searches through MCP tools. Its
main use here is memory shared by Claude and Codex in the same project. It needs
Node 24, which `ai-toolkit` installs through mise; nothing is provisioned
automatically.

```sh
ai-toolkit install memory 2.2.3   # Node 24 via mise, exact server version
ai-toolkit memory claude          # register once for each client (user level)
ai-toolkit memory codex
```

On the Mac, use `make ai-toolkit ARGS='install memory 2.2.3'`
and `ARGS='memory claude'`. Restart the client afterwards.

The registered command is `ai-toolkit memory-server` (in the guest,
`/usr/local/bin/ai-toolkit`). On the Mac it is `scripts/ai_toolkit.sh` in your
checkout, so keep that checkout on a branch that contains this command.
It refuses to start outside a Git checkout and stores each repository in its own
private file, `~/.local/share/ai-toolkit/memory/projects/NAME-ID.jsonl`, shared by
that repository's worktrees. Separate clones get separate files; delete those
files when the clone is gone. Before relying on it with Codex, check
once that `codex -C OTHER_REPO` uses OTHER_REPO's file. Store no tokens, secrets or customer data, and review
the file before reusing or backing it up. Remove it with
`claude mcp remove --scope user memory` or `codex mcp remove memory`.

## References

- [OpenAI Docs MCP](https://developers.openai.com/learn/docs-mcp)
- [Serena](https://github.com/oraios/serena)

## Native qualification pilot

See [the native code-intelligence pilot](ai-pilot.md) for six-interface opt-in
configuration, checkout isolation, Codebase Memory and benchmark evidence.
It is separate from normal setup; no rollout is enabled.
