#!/usr/bin/env bash
# Read-only diagnostics for an operator-approved development session in Lima.
set -euo pipefail

usage() {
  printf '%s\n' 'Usage: agent-capabilities --local | agent-capabilities OWNER/REPO' \
    'Run the full check in the intended guest Herdr pane, from the actual agent session.' \
    'Use an authorized GitHub repository. No credentials or command output are printed.'
}
if [[ $# != 1 ]]; then usage >&2; exit 2; fi
if [[ $1 == --help ]]; then usage; exit 0; fi
if [[ $(uname -s) != Linux || $(id -u) == 0 ]]; then
  echo 'Use an unprivileged Linux guest session.' >&2
  exit 2
fi

failed=0
probe() {
  local label=$1
  shift
  if timeout 20 "$@" </dev/null >/dev/null 2>&1; then
    printf 'PASS %s\n' "$label"
  else
    printf 'FAIL %s\n' "$label"
    failed=1
  fi
}
probe 'Git executable' git --version
probe 'GitHub CLI executable' gh --version
probe 'Herdr executable' herdr --version
probe 'Workspace command' ws --help
probe 'Claude Code executable' claude --version
probe 'Codex executable' codex --version
if [[ $1 != --local ]]; then
  repo=$1
  if [[ ! $repo =~ ^[[:alnum:]][[:alnum:]_.-]*/[[:alnum:]][[:alnum:]_.-]*$ ]]; then
    usage >&2
    exit 2
  fi
  # Only read operations against an explicitly selected GitHub repository.
  owner=${repo%%/*}
  probe 'GitHub Git read' env GIT_TERMINAL_PROMPT=0 DEVBOX_GITHUB_OWNER="$owner" \
    git ls-remote --exit-code "https://github.com/$repo.git" HEAD
  probe 'GitHub CLI read' env GH_PROMPT_DISABLED=1 DEVBOX_GITHUB_OWNER="$owner" \
    gh repo view "$repo" --json nameWithOwner
  # Never create, send input to, stop, or switch other panes from this probe.
  if [[ -n ${HERDR_PANE_ID:-} ]]; then
    probe 'Herdr server status' herdr status server
    probe 'Herdr pane listing' herdr pane list
  else
    printf '%s\n' 'FAIL Herdr context: run in the intended Herdr pane.'
    failed=1
  fi
fi
exit "$failed"
