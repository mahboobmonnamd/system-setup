# fzf configuration — Catppuccin Latte colors, fd-powered search, previews.

# Default input: fd (fast, respects .gitignore, includes hidden files)
if (( $+commands[fd] )); then
  _fzf_fd=fd
elif (( $+commands[fdfind] )); then
  _fzf_fd=fdfind
fi
if [[ -n $_fzf_fd ]]; then
  export FZF_DEFAULT_COMMAND="$_fzf_fd --type f --hidden --follow --exclude .git"
  export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
  export FZF_ALT_C_COMMAND="$_fzf_fd --type d --hidden --follow --exclude .git"
  if [[ $OSTYPE == darwin* ]]; then
    export FZF_DEFAULT_COMMAND="$_fzf_fd --type f --hidden --exclude .git"
    export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
    export FZF_ALT_C_COMMAND="$_fzf_fd --type d --hidden --exclude .git"
  fi
fi
unset _fzf_fd

# Look & feel: Catppuccin Latte (light) palette + rounded border.
# Ctrl-/ toggles the preview pane in any fzf window.
export FZF_DEFAULT_OPTS="
  --height=60% --layout=reverse --border=rounded --info=inline
  --prompt='❯ ' --pointer='▶' --marker='✓'
  --bind 'ctrl-/:toggle-preview'
  --color=bg+:#ccd0da,bg:#eff1f5,spinner:#dc8a78,hl:#d20f39
  --color=fg:#4c4f69,header:#d20f39,info:#8839ef,pointer:#dc8a78
  --color=marker:#7287fd,fg+:#4c4f69,prompt:#8839ef,hl+:#d20f39
"

# Ctrl-T (insert file path): bounded preview; avoid reading entire files.
export FZF_CTRL_T_OPTS="
  --preview 'head -n 300 -- {}'
  --preview-window=right:55%:wrap
"

# Alt-C (cd to directory): preview directory entries.
export FZF_ALT_C_OPTS="
  --preview 'ls -la {}'
  --preview-window=right:50%
"

# fzf-tab: use the same look for tab completion; preview dirs when cd-ing
if [[ $OSTYPE == darwin* ]] && (( ! $+commands[eza] )); then
  zstyle ':fzf-tab:complete:cd:*' fzf-preview 'ls -la -- "$realpath"'
  zstyle ':fzf-tab:complete:__zoxide_z:*' fzf-preview 'ls -la -- "$realpath"'
else
  zstyle ':fzf-tab:complete:cd:*' fzf-preview 'eza --color=always --icons $realpath'
  zstyle ':fzf-tab:complete:__zoxide_z:*' fzf-preview 'eza --color=always --icons $realpath'
fi

# Mac previews retain bounded output and the light palette without running a
# second process until the picker is opened.
if [[ $OSTYPE == darwin* ]]; then
  if (( $+commands[bat] )); then
    export FZF_CTRL_T_OPTS="--preview 'bat --color=always --style=numbers --line-range=:300 -- {}' --preview-window=right:55%:wrap"
  fi
  if (( $+commands[eza] )); then
    export FZF_ALT_C_OPTS="--preview 'eza --color=always --icons --tree --level=2 -- {}' --preview-window=right:50%"
  fi
  zstyle ':fzf-tab:*' fzf-flags --color=bg+:#ccd0da,bg:#eff1f5,fg:#4c4f69,hl:#d20f39
fi
