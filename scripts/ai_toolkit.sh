#!/usr/bin/env bash
# Explicit, user-operated inspection, MCP registration and optional manual install.
set -euo pipefail

memory_node=24
# Fixed under HOME: Codex starts MCP servers with only HOME, PATH and a few other variables.
memory_home="$HOME/.local/share/ai-toolkit/memory"
memory_entry="$memory_home/server/node_modules/@modelcontextprotocol/server-memory/dist/index.js"

usage() {
    echo "Usage: ai-toolkit docs <claude|codex> openai | install <serena|memory> <version> | serena <claude|codex|cursor> | memory <claude|codex> | status"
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
    serena)
        # Read-only navigation: subagents share their parent's server, so an edit
        # tool could write into a different worktree from the one they work in.
        [[ $# == 2 ]] || { usage; exit 2; }
        case "$2" in claude|codex|cursor) ;; *) usage; exit 2 ;; esac
        bin=$(command -v serena) ||
            { echo "Serena is not installed; run: ai-toolkit install serena VERSION" >&2; exit 1; }
        context="$HOME/.serena/contexts/ai-toolkit-readonly.yml"
        mkdir -p "${context%/*}"
        cat >"$context" <<'YAML'
# Written by ai-toolkit; local changes are replaced.
description: Read-only code navigation, safe with worktrees and subagents
prompt: |
  Serena provides read-only, symbol-level code navigation for the checkout this
  server was started in. Use it for symbols, definitions, implementations,
  references and diagnostics, and edit with your normal tools. A subagent working
  in another git worktree must use normal search there instead.
excluded_tools:
  - activate_project
  - create_text_file
  - read_file
  - execute_shell_command
  - find_file
  - list_dir
  - search_for_pattern
  - replace_symbol_body
  - insert_after_symbol
  - insert_before_symbol
  - replace_content
  - replace_in_files
  - rename_symbol
  - safe_delete_symbol
  - onboarding
  - write_memory
  - read_memory
  - list_memories
  - edit_memory
  - delete_memory
  - rename_memory
tool_description_overrides: {}
single_project: true
structured_tool_output: false
YAML
        # A mode is applied after Serena's base modes, so it also removes tools that
        # the JetBrains backend or a mode would add back to the context's list.
        mode="$HOME/.serena/modes/ai-toolkit-readonly.yml"
        mkdir -p "${mode%/*}"
        {
            printf '%s\n' '# Written by ai-toolkit; local changes are replaced.' \
                'name: ai-toolkit-readonly' 'description: No editing or code execution' \
                'prompt: ""' 'excluded_tools:'
            sed -n '/^excluded_tools:/,/^tool_description_overrides:/s/^  - /  - /p' "$context"
            printf '  - %s\n' delete_lines replace_lines insert_at_line serena_repl \
                jet_brains_rename jet_brains_move jet_brains_safe_delete \
                jet_brains_inline_symbol jet_brains_debug
        } >"$mode"
        # "tools" and "LSP" override global settings; "repl" would run Python code.
        server_args=(--context "$context" --add-mode "$mode" --language-backend LSP
            --agent-interface tools --enable-web-dashboard false)
        if [[ $2 != cursor ]]; then
            if "$2" mcp get serena >/dev/null 2>&1; then
                echo "serena already configured; leaving it unchanged (to replace it: $2 mcp remove serena)"
            elif [[ $2 == claude ]]; then
                claude mcp add --scope user serena -- "$bin" start-mcp-server --project-from-cwd "${server_args[@]}"
            else
                codex mcp add serena -- "$bin" start-mcp-server --project-from-cwd "${server_args[@]}"
            fi
        else
            # Cursor does not start servers in the project directory, so each checkout
            # names its folder in its own project file.
            root=$(git rev-parse --show-toplevel 2>/dev/null) ||
                { echo "serena cursor: run inside the project's Git checkout" >&2; exit 1; }
            # A native Cursor client cannot execute paths installed only in the guest.
            case "$(cd "$root" && pwd -P)" in
                /mnt/devbox-shared|/mnt/devbox-shared/*)
                    echo "Register Cursor from macOS for a shared checkout, not from Lima." >&2
                    exit 1 ;;
            esac
            config="$root/.cursor/mcp.json"
            if [[ -e $config || -L $config || -L $root/.cursor ]]; then
                echo "$config exists or is behind a link; leaving it unchanged. Add a server that runs:" >&2
                echo "$bin start-mcp-server --project \${workspaceFolder} ${server_args[*]}" >&2
                exit 1
            fi
            if [[ $bin$context$mode == *[\"\\]* ]]; then
                echo "serena cursor: a quote or backslash in a path cannot be written to JSON" >&2; exit 1
            fi
            mkdir -p "$root/.cursor"
            # shellcheck disable=SC2016  # Cursor expands ${workspaceFolder} itself.
            printf '{"mcpServers": {"serena": {"command": "%s", "args": ["start-mcp-server", "--project", "${workspaceFolder}", "--context", "%s", "--add-mode", "%s", "--language-backend", "LSP", "--agent-interface", "tools", "--enable-web-dashboard", "false"]}}}\n' \
                "$bin" "$context" "$mode" >"$config"
            # The file holds this machine's paths; keep it out of commits.
            if ! git -C "$root" check-ignore -q .cursor/mcp.json; then
                exclude=$(git -C "$root" rev-parse --path-format=absolute --git-path info/exclude)
                mkdir -p "${exclude%/*}"
                printf '\n/.cursor/mcp.json\n' >>"$exclude"
            fi
            echo "wrote $config"
        fi ;;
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
