# Native code-intelligence qualification (not a rollout)

This is an **opt-in pilot**, not part of make setup or any login hook. Keep
existing client registrations, approved permissions, authentication and memory
files. Do not activate on production checkouts until the gates below pass.
No model usage is incurred by the plan, fixture, configuration or collector.
The full benchmark must be explicitly operated, within a user-approved budget.

Native Mac is the default for ai-toolkit; the existing guest remains available
with AI_TOOLKIT_LIMA=1. The new qualification commands run locally only.
Use Python 3.10+ and the existing uv package manager.

## Inventory and install

    make ai-toolkit
    make ai-toolkit AI_TOOLKIT_LIMA=1
    make ai-pilot
    make ai-benchmark

The inventory probes executable paths, not actual installation/connection
status; Cursor and Bob IDE may be installed as GUI apps without a CLI on PATH.
Inspect all client MCP settings and versions before trusting a pilot. Install
only after closing relevant sessions, using the exact pinned packages:

    make ai-pilot ARGS='install serena'
    make ai-pilot ARGS='install codebase-memory-mcp'

These commands install packages, not their native auto-registration installers.
No CBM hooks, global MCP settings or new services are installed. CBM's pilot
cache is private and shared across pilot worktrees. CBM daemon coordination is account-wide, not cache-scoped. The tagged binary
can automatically retire strictly older permanent daemons on bootstrap. The
pilot performs an observation-only daemon status preflight and refuses
permanent, older, stopping or unresponsive instances. Same-release
session-managed instances still have upstream build/cache admission checks.
Because status and startup are not atomic across unrelated processes, qualify
CBM in a dedicated local test account if other CBM users/processes could race;
do not stop or change another daemon. This is a live safety gate, not a
claim of complete process isolation. Watchers and automatic indexing are disabled
for the private pilot cache. Use only approved code and model accounts.

## Fixture and adapters

Use an empty, new directory (parent must already exist). The fixture has an
ordinary checkout and two linked worktrees with deliberately different source.

    make ai-pilot ARGS='fixture --directory /private/tmp/ai-pilot-demo'
    make ai-pilot ARGS='configure --root /private/tmp/ai-pilot-demo/worktrees/alpha --pilot --clients all --profile serena'
    make ai-pilot ARGS='configure --root /private/tmp/ai-pilot-demo/worktrees/beta --pilot --clients all --profile serena'

For real repository benchmarks, create an independent local clone fixture at an exact
committed revision (never read uncommitted work from the active checkout):

    make ai-pilot ARGS='fixture --directory /private/tmp/pilot-real --source /path/to/project --revision FULL_COMMIT_SHA'

The fixture removes its clone origin and creates separate linked worktrees.
Use a separate disposable checkout for each benchmark configuration. The
pilot refuses primary checkouts and linked worktrees outside registered
fixtures, and preserves differing existing configs.
The generated configs contain only local command paths; they are excluded via
Git's local info/exclude (shared by linked worktrees), never committed. This is
why an approved disposable repository is preferred over an active repository.

| Interface | Config candidate | Live qualification |
|---|---|---|
| Claude Code | .mcp.json | Launch inside worktree, inspect /mcp |
| Codex | .codex/config.toml | Trust explicitly if appropriate, inspect MCP list |
| Cursor | .cursor/mcp.json | Open exact folder, inspect project MCP settings |
| Copilot CLI | .mcp.json | Trust directory if appropriate, inspect /mcp |
| Bob IDE | .bob/mcp.json | Open exact folder, inspect MCP tab |
| Bob Shell | .bob/mcp.json | Launch from exact root, inspect bob mcp list |

Bob IDE/Shell and Claude/Copilot share their respective candidate files; test
each interface, not merely file creation. Existing global Serena registrations
may overlap; disable them only in the disposable benchmark session using the
client's own controls. No automatic changes to global servers or tool approvals.
If a GUI launches MCP from outside the configured checkout, the guard refuses
to start. Record this as a failed qualification, not a reason to bypass it.

The pilot tool proxy only advertises permitted navigation tools and rejects
unlisted calls, unknown MCP methods and sibling checkout path arguments. A
reused parent MCP session remains bound to the parent's root: a subagent in
another worktree must use its native tools or a separately started server.
Worktrees and this proxy are not OS security boundaries. Review project config,
language servers, symlinks and employer security policy; keep existing sandbox
boundaries. Missing tools or results are failures, not evidence of absence.

## CBM, scoped to the current checkout

From a pilot worktree, use the absolute path to the setup script:

    cd /private/tmp/ai-pilot-demo/worktrees/alpha
    python3 -I ~/Developer/system-setup/scripts/ai_pilot.py cbm index --root "$PWD" --pilot
    python3 -I ~/Developer/system-setup/scripts/ai_pilot.py cbm query --root "$PWD" --pilot --tool search_graph --arguments '{"name_pattern":"checkout_identity"}'

The index name is derived from the canonical path. A source fingerprint
includes HEAD, tracked and unignored files; missing, stale and wrong-scope
manifests fail closed. Changes while indexing invalidate the candidate; freshness is also rechecked after each query. Do not
rely on snapshot freshness in a concurrently edited checkout; run while idle.
Indexing and queries use a per-worktree lock. Only one active CBM MCP session
per worktree is permitted during the pilot; close it before CLI queries or
starting another client on the same root. Distinct worktrees may run concurrently. CBM remains an approximate
static analysis tool. The pilot's MCP toolset is deliberately narrower than
upstream; unsupported tool/parameter combinations are refused.

To compare profiles, create fresh linked worktrees or roll back the exact
generated config before switching. Profiles: native (no config), serena,
cbm (explicit graph first), combined-cli (Serena MCP plus scoped CBM CLI),
both (explicit graph first). The pilot generates project-local configs only.

## Benchmark screening (no unattended model calls)

    make ai-benchmark ARGS=plan

Run the 40 screening sessions (two clients, five profiles, four tasks; 32 baseline comparisons) only
within the approved usage budget. Begin with a single task and profile pair.
Capture the structured result from the installed client, for example Claude's
print JSON output, Codex exec JSON/NDJSON, Cursor print JSON, Bob Shell
bob run --format json. Verify installed command help before running; do not
bypass prompts or permissions. Use read-only prompts for search/trace/impact
and review, and fresh isolated worktrees for any writing task. Copilot CLI
/usage and Bob IDE usage/context breakdown require operator evidence (do not
treat context occupancy as cumulative billed tokens). No paid model calls are
automated in CI.

Capture JSON in a private file; it may include source, prompts and responses.
The evidence collector extracts numeric usage fields only and preserves
vendor-specific meanings (do not double-count cached input):

    python3 -I scripts/ai_benchmark.py record --client bob-shell --client-version VERSION --model MODEL --profile serena --task trace --revision COMMIT --fixture FIXTURE_ID --snapshot SOURCE_FINGERPRINT --pair-id PAIR_ID --run-id TEST_ID --tool-evidence unverified --quality unverified --input PRIVATE_RESULT.json --output PRIVATE_EVIDENCE.jsonl

Capture the source fingerprint before and after running each profile using the
pilot inspect command; keep the same fixture snapshot, task, pair ID and model
for paired runs. Compare saved evidence with ai-benchmark summarize --input
PRIVATE_EVIDENCE.jsonl. Only matched quality-pass pairs with compatible
documented token fields contribute to the median, stratified by client version,
model, fixture and revision. No inferred missing values.

Use manual numeric JSON for Bob IDE and Copilot (fields shown in
scripts/ai_benchmark.py). Record elapsed seconds, peak RSS MiB, accuracy,
client version and same model/prompt/commit for comparable tests. Unavailable
metrics are null/unmeasured. Store only sanitized aggregates, not raw
transcripts, in any review. No model calls, token estimates or qualification
passes are fabricated by the collector.

## Gates before rollout

- [ ] Verify real installed client versions, local configuration discovery and
  actual allowed tool schemas independently for all six interfaces.
- [ ] Test both worktrees using distinct source, negative sibling and external
  path requests, subagent handoff, changed source, and a tracked config conflict.
  Confirm no wrong worktree results. Test each client, including both Bob modes.
- [ ] Run real CBM index, query, refresh and scoped deletion; confirm no hook,
  watcher, unexpected UI, global server or cross-worktree query.
- [ ] Check 1, 3, 5, then 10 concurrent worktrees for RAM, swap, CPU and disk
  growth; verify idle cleanup. No unrelated process should be stopped.
- [ ] Record baseline, Serena, CBM, combined-CLI and both-MCP comparisons.
  Verify quality independently, measure median token/credit usage where
  available, and compare setup/elapsed time and resources. Proposed adoption:
  at least 15% median relevant token reduction or demonstrably improved quality
  without unacceptable resource cost; no quality regression.
- [ ] Independently review the exact candidate and evidence; approve per-client
  rollout explicitly. An unavailable or unverified check never passes.

No general rollout command is included in this PR. Only after qualification
should a separate change establish defaults for normal development.

## Rollback

Close the pilot client first, then remove only configurations whose complete
contents still match what the toolkit generated:

    make ai-pilot ARGS='rollback --root /private/tmp/ai-pilot-demo/worktrees/alpha --pilot --clients all --profile serena'

A modified or user-owned file is preserved. Local Git exclude entries remain.
Delete only a specific derived CBM index from its worktree (no source deletion):

    python3 -I ~/Developer/system-setup/scripts/ai_pilot.py cbm delete --root "$PWD" --pilot

Use existing Git worktree cleanup rules; retain any uncommitted work. The pilot
does not remove worktrees, branches, user packages, credentials, or shared caches.

## Upstream references

- [Serena client and worktree configuration](https://oraios.github.io/serena/02-usage/030_clients.html)
- [CBM v0.13.0](https://github.com/DeusData/codebase-memory-mcp/tree/v0.13.0)
- [Copilot CLI project MCP configuration](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)
- [Bob IDE MCP](https://bob.ibm.com/docs/ide/configuration/mcp/mcp-in-bob)
- [Bob Shell MCP](https://bob.ibm.com/docs/shell/configuration/mcp/mcp-bobshell)
- [Bob Shell structured metrics](https://bob.ibm.com/docs/shell/getting-started/start-bobshell-non-interactive)
