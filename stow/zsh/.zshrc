# ~/.zshrc — runs for every interactive shell. Read top to bottom.
# Layout: environment -> completion -> keys -> tools -> Mac plugins -> prompt.
# Linux retains the distribution-provided plugin and prompt setup.

# --- Homebrew --------------------------------------------------------------
# Puts brew's tools on PATH and sets HOMEBREW_PREFIX. Must come first.
# Apple Silicon: /opt/homebrew — Intel: /usr/local
if [[ $OSTYPE == darwin* ]]; then
  typeset -U path fpath
  _setup_brew=''
  if [[ -x /opt/homebrew/bin/brew ]]; then
    _setup_brew=/opt/homebrew
  elif [[ -x /usr/local/bin/brew ]]; then
    _setup_brew=/usr/local
  fi
  # Keep the inherited environment when it is already usable. Ensure fpath
  # explicitly: non-login shells need the Homebrew completion directories too.
  if [[ -n $_setup_brew ]]; then
    if [[ ${HOMEBREW_PREFIX-} != $_setup_brew || -z ${HOMEBREW_CELLAR-} || -z ${HOMEBREW_REPOSITORY-} || ":$PATH:" != *":$_setup_brew/bin:"* || ":$PATH:" != *":$_setup_brew/sbin:"* ]]; then
      eval "$("$_setup_brew/bin/brew" shellenv)"
    fi
    for _setup_completion in "$_setup_brew/share/zsh/site-functions" "$_setup_brew/share/zsh-completions"; do
      [[ ! -d $_setup_completion ]] || fpath=("$_setup_completion" $fpath)
    done
    unset _setup_completion
  fi
  unset _setup_brew
fi

# --- Exports (EDITOR, colors, PATH: rustup / cargo / ~/.local/bin) ---------
source "$HOME/.config/zsh/exports.zsh"

# --- History (file-based; atuin adds the searchable DB on top) -------------
HISTFILE=~/.zsh_history
HISTSIZE=50000
SAVEHIST=50000
setopt share_history        # every terminal sees the same history live
setopt hist_ignore_space    # leading space = don't record (for sensitive cmds)
setopt hist_ignore_all_dups
setopt hist_save_no_dups
setopt hist_find_no_dups
setopt append_history

# --- Linux plugins --------------------------------------------------------
# macOS plugins load later, after completion and tool key bindings.
[[ $OSTYPE == darwin* ]] || source "$HOME/.config/zsh/plugins.zsh"

# --- Completion ------------------------------------------------------------
# Keep the completion security audit; use a separate Mac cache for the new
# completion layout so stale Zinit entries cannot be reused.
autoload -Uz compinit
if [[ $OSTYPE == darwin* ]]; then
  compinit -d "${ZDOTDIR:-$HOME}/.zcompdump-system-setup-$ZSH_VERSION"
else
  compinit
fi
zstyle ':completion:*' matcher-list 'm:{a-z}={A-Za-z}'   # case-insensitive
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"  # colored entries
if [[ $OSTYPE == darwin* ]] && { (( ! $+commands[fzf] )) ||
    [[ ! -r "${HOMEBREW_PREFIX:-/opt/homebrew}/opt/fzf-tab/share/fzf-tab/fzf-tab.zsh" ]]; }; then
  zstyle ':completion:*' menu select                       # native completion without fzf-tab
else
  zstyle ':completion:*' menu no                           # fzf-tab owns the menu
fi
if [[ $OSTYPE == darwin* ]]; then
  zstyle ':completion:*:descriptions' format '[%d]'
  zstyle ':completion:*:git-switch:*' sort false
fi

# Homebrew installs kubectl completion in site-functions on macOS. Leave the
# existing lazy completion on Linux; do not wrap the native Mac command.
if [[ $OSTYPE != darwin* ]] && (( $+commands[kubectl] )); then
  kubectl() {
    unfunction kubectl
    source <(command kubectl completion zsh)
    command kubectl "$@"
  }
fi

# --- Keybindings (emacs + zle widgets) -------------------------------------
autoload -Uz edit-command-line
autoload -Uz up-line-or-beginning-search
autoload -Uz down-line-or-beginning-search
zle -N edit-command-line
zle -N up-line-or-beginning-search
zle -N down-line-or-beginning-search

bindkey -e                       # emacs-style line editing (default-friendly)
WORDCHARS=''                     # word-jumps stop at / _ - . (path-friendly)

# Prefix-aware history: ↑/↓ (and Ctrl-P/N) only cycle commands that share
# the current line as a prefix. Empty line → full history. Atuin still owns Ctrl-R.
bindkey '^P' up-line-or-beginning-search
bindkey '^N' down-line-or-beginning-search
bindkey '^[[A' up-line-or-beginning-search   # ↑
bindkey '^[[B' down-line-or-beginning-search # ↓
bindkey '^[OA' up-line-or-beginning-search   # ↑ (application cursor mode)
bindkey '^[OB' down-line-or-beginning-search # ↓ (application cursor mode)

bindkey '^[[1;3C' forward-word         # Option+Right
bindkey '^[[1;3D' backward-word        # Option+Left
bindkey '^[^?' backward-kill-word      # Option+Delete (ESC+DEL)
bindkey '^[\b' backward-kill-word      # Option+Delete (ESC+Backspace)
bindkey '^[[3;3~' kill-word            # Option+Fn+Delete (forward word)
bindkey '^X^E' edit-command-line       # Ctrl-X Ctrl-E → edit line in $EDITOR

# Shift+Enter can arrive as CSI-u / xterm sequences in terminal panes. Treat them as Enter so the shell stays
# usable; Claude Code / Codex interpret the same sequences as newline.
bindkey '\e[13;2u' accept-line         # CSI-u Shift+Enter
bindkey '\e[27;2;13~' accept-line      # xterm modifyOtherKeys Shift+Enter

# VSCode/Cursor terminal sends ^W for Ctrl+Backspace instead of ESC+DEL.
# Re-bind so it stops at word boundaries, not the whole line.
if [[ "$TERM_PROGRAM" == "vscode" ]]; then
  bindkey '^W' backward-kill-word
fi

# --- Aliases & functions ---------------------------------------------------
source "$HOME/.config/zsh/aliases.zsh"
source "$HOME/.config/zsh/functions.zsh"

# --- fzf configuration (theme, previews, defaults) -------------------------
source "$HOME/.config/zsh/fzf.zsh"

# --- Tool hooks ------------------------------------------------------------
# Each prints shell code we eval. Order matters: atuin after fzf so atuin
# owns Ctrl-R (fzf keeps Ctrl-T files / Alt-C dirs). Up/Down stay prefix-aware
# because atuin is started with --disable-up-arrow.
(( $+commands[mise] )) && eval "$(mise activate zsh)"                    # runtime versions (node/go/py)
(( $+commands[zoxide] )) && eval "$(zoxide init zsh)"                      # `z <dir>` smart jumping
(( $+commands[direnv] )) && eval "$(direnv hook zsh)"                      # auto-load .envrc per project
if (( $+commands[fzf] )); then
  if _fzf_init="$(fzf --zsh 2>/dev/null)"; then
    if [[ $OSTYPE == darwin* ]] && (( $+commands[atuin] )); then
      # Atuin owns Ctrl-R; preserve fzf history when Atuin is absent.
      FZF_CTRL_R_COMMAND= eval "$_fzf_init"
    else
      eval "$_fzf_init"
    fi
  elif [[ -r /usr/share/doc/fzf/examples/key-bindings.zsh ]]; then
    source /usr/share/doc/fzf/examples/key-bindings.zsh
    [[ ! -r /usr/share/doc/fzf/examples/completion.zsh ]] || source /usr/share/doc/fzf/examples/completion.zsh
  fi
  unset _fzf_init
fi                            # Ctrl-T, Alt-C, **<Tab>
(( $+commands[atuin] )) && eval "$(atuin init zsh --disable-up-arrow)"    # Ctrl-R history search
if [[ $OSTYPE == darwin* ]]; then
  source "$HOME/.config/zsh/plugins.zsh"
  # Determine the identity once per shell. The prompt uses env_var modules
  # rather than running id/uname/hostname on every command.
  unset SYSTEM_SETUP_PROMPT_ROOT SYSTEM_SETUP_PROMPT_SSH SYSTEM_SETUP_PROMPT_MAC
  if (( EUID == 0 )); then
    export SYSTEM_SETUP_PROMPT_ROOT="ROOT · ${HOST%%.*}"
  elif [[ -n ${SSH_CONNECTION-}${SSH_TTY-} ]]; then
    export SYSTEM_SETUP_PROMPT_SSH="SSH · $USERNAME@${HOST%%.*}"
  else
    export SYSTEM_SETUP_PROMPT_MAC="MAC · ${HOST%%.*}"
  fi
  if [[ -z ${STARSHIP_CONFIG-} && -r "$HOME/.config/starship-macos.toml" ]]; then
    export STARSHIP_CONFIG="$HOME/.config/starship-macos.toml"
  fi
elif [[ $OSTYPE == linux* && -r /usr/local/share/devbox/starship.toml ]]; then
  export STARSHIP_CONFIG=/usr/local/share/devbox/starship.toml
fi
(( $+commands[starship] )) && eval "$(starship init zsh)"                    # the prompt — keep last

if [[ $OSTYPE == linux* && -r /usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh ]]; then
  source /usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
fi
# --- Machine-local overrides (gitignored — secrets live here) --------------
# Seeded by `make stow` from env.local.zsh.example if missing.
[[ ! -f "$HOME/.config/zsh/env.local.zsh" ]] || source "$HOME/.config/zsh/env.local.zsh"

# On the Mac, syntax highlighting must follow every other ZLE plugin.
if [[ $OSTYPE == darwin* ]]; then
  _setup_highlight="${HOMEBREW_PREFIX:-/opt/homebrew}/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh"
  [[ ! -r $_setup_highlight ]] || source "$_setup_highlight"
  unset _setup_highlight
fi
