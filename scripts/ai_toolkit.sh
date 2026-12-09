#!/usr/bin/env bash
# Explicit, user-operated inspection, MCP registration and optional manual install.
set -euo pipefail

memory_node=24
# Fixed under HOME: Codex starts MCP servers with only HOME, PATH and a few other variables.
memory_home="$HOME/.local/share/ai-toolkit/memory"
memory_entry="$memory_home/server/node_modules/@modelcontextprotocol/server-memory/dist/index.js"

usage() {
    echo "Usage: ai-toolkit docs <claude|codex> openai | install <serena|memory> <version> | memory <claude|codex> | status"
}

case "${1:-}" in
    docs)
        [[ $# == 3 ]] || { usage; exit 2; }
        case "$3" in
            openai) name=openaiDeveloperDocs; url=https://developers.openai.com/mcp ;;
            *) usage; exit 2 ;;
        esac
        case "$2" in
            claude)
                if claude mcp get "$name" >/dev/null 2>&1; then
                    echo "$name already configured; leaving it unchanged"
                else
                    claude mcp add --scope user --transport http "$name" "$url"
                fi ;;
            codex)
                if codex mcp get "$name" >/dev/null 2>&1; then
                    echo "$name already configured; leaving it unchanged"
                else
                    codex mcp add "$name" --url "$url"
                fi ;;
            *) usage; exit 2 ;;
        esac ;;
    install)
        [[ $# == 3 && "$3" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { usage; exit 2; }
        case "$2" in
            serena) uv tool install "serena-agent==$3" ;;
            memory)
                command -v mise >/dev/null || { echo "mise is required to install Node $memory_node" >&2; exit 1; }
                mkdir -p "$memory_home/server"
                # Run outside any checkout so project mise configuration is not read.
                cd "$memory_home"
                mise install "node@$memory_node"
                mise exec "node@$memory_node" -- npm install --prefix server --save-exact \
                    --no-fund --no-audit "@modelcontextprotocol/server-memory@$3" ;;
            *) usage; exit 2 ;;
        esac ;;
    memory)
        # Registered once per client; memory-server picks a separate file per repository.
        [[ $# == 2 ]] || { usage; exit 2; }
        # Prefer the installed command (guest) over a path into a working checkout.
        self=$(command -v ai-toolkit || readlink -f "$0")
        case "$2" in
            claude|codex)
                if "$2" mcp get memory >/dev/null 2>&1; then
                    echo "memory already configured; leaving it unchanged"
                elif [[ $2 == claude ]]; then
                    claude mcp add --scope user memory -- bash "$self" memory-server
                else
                    codex mcp add memory -- bash "$self" memory-server
                fi ;;
            *) usage; exit 2 ;;
        esac ;;
    memory-server)
        # Started by the client in the project directory. Worktrees of one repository
        # share a file; there is no shared graph outside a Git checkout.
        [[ $# == 1 ]] || { usage; exit 2; }
        [[ -f $memory_entry ]] || { echo "memory MCP not installed; run: ai-toolkit install memory VERSION" >&2; exit 1; }
        common=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) ||
            { echo "memory MCP: start the client inside a Git checkout" >&2; exit 1; }
        if [[ ${common##*/} == .git ]]; then project=${common%/.git}; else project=${common%.git}; fi
        project=${project##*/}
        id=$(printf '%s' "$common" | git hash-object --stdin)
        umask 077
        mkdir -p "$memory_home/projects"
        export MEMORY_FILE_PATH="$memory_home/projects/$project-${id:0:12}.jsonl"
        cd "$memory_home"
        exec mise exec "node@$memory_node" -- node "$memory_entry" ;;
    status)
        [[ $# == 1 ]] || { usage; exit 2; }
        failed=0
        for client in claude codex; do
            if command -v "$client" >/dev/null; then
                "$client" mcp list || { echo "$client: MCP listing failed" >&2; failed=1; }
            else
                echo "$client: not installed on this machine" >&2; failed=1
            fi
        done
        if command -v uv >/dev/null; then uv tool list || failed=1; else echo "uv: not installed" >&2; failed=1; fi
        if [[ -f $memory_entry ]]; then
            grep -h -o '"@modelcontextprotocol/server-memory": *"[^"]*"' "$memory_home/server/package.json" || true
        else
            echo "memory MCP: not installed (optional)"
        fi
        exit "$failed" ;;
    *) usage; exit 2 ;;
esac
