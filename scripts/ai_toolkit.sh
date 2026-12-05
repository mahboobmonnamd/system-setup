#!/usr/bin/env bash
# Explicit, user-operated setup. Never run during provisioning or agent startup.
set -euo pipefail

usage() {
    echo "Usage: bash scripts/ai_toolkit.sh docs <claude|codex> <context7|openai> | install <serena|graphify> <version> | status"
}

case "${1:-}" in
    docs)
        [[ $# == 3 ]] || { usage; exit 2; }
        case "$3" in
            context7) name=context7; url=https://mcp.context7.com/mcp ;;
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
            serena) package=serena-agent ;;
            graphify) package=graphifyy ;;
            *) usage; exit 2 ;;
        esac
        uv tool install "$package==$3" ;;
    status)
        [[ $# == 1 ]] || { usage; exit 2; }
        failed=0
        for client in claude codex; do
            if command -v "$client" >/dev/null; then
                "$client" mcp list || { echo "$client: MCP listing failed" >&2; failed=1; }
            fi
        done
        if command -v uv >/dev/null; then uv tool list || failed=1; fi
        exit "$failed" ;;
    *) usage; exit 2 ;;
esac
