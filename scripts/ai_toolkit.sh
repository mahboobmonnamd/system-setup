#!/usr/bin/env bash
# Guest toolkit: provision from devctl as the unprivileged agent; no agent startup hooks.
set -euo pipefail

usage() {
    echo "Usage: bash scripts/ai_toolkit.sh docs <claude|codex> openai | install <serena|graphify> <version> | status"
}

case "${1:-}" in
    provision)
        [[ $# == 1 && $(id -u) != 0 ]] || { usage; exit 2; }
        # Install exact reviewed package releases; never install their optional skills.
        uv tool install --python /usr/bin/python3 serena-agent==2.1.0
        uv tool install --python /usr/bin/python3 graphifyy==0.9.126
        # Seed once per client, preserving existing entries and future user opt-outs.
        state="${XDG_STATE_HOME:-$HOME/.local/state}/system-setup"
        mkdir -p "$state"
        for client in claude codex; do
            if [[ ! -e "$state/openai-docs-$client" ]]; then
                bash "$0" docs "$client" openai
                touch "$state/openai-docs-$client"
            fi
        done ;;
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
            else
                echo "$client: not installed on this machine" >&2
                failed=1
            fi
        done
        if command -v uv >/dev/null; then uv tool list || failed=1; else echo "uv: not installed" >&2; failed=1; fi
        exit "$failed" ;;
    *) usage; exit 2 ;;
esac
