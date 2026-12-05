# Interactive guest shell only; batch execution remains Bash.
[[ -o interactive ]] || return
export PATH="$HOME/.local/bin:$PATH"
HISTFILE="$HOME/.zsh_history"
HISTSIZE=50000
SAVEHIST=50000
setopt share_history hist_ignore_space hist_ignore_all_dups
bindkey -e
autoload -Uz compinit
compinit
ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=#74798b,italic'
source /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh
source /usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
# Keep navigation and history behavior consistent with the Mac.
autoload -Uz up-line-or-beginning-search down-line-or-beginning-search edit-command-line
zle -N up-line-or-beginning-search
zle -N down-line-or-beginning-search
zle -N edit-command-line
WORDCHARS=''
bindkey '^P' up-line-or-beginning-search
bindkey '^N' down-line-or-beginning-search
bindkey '^[[A' up-line-or-beginning-search
bindkey '^[[B' down-line-or-beginning-search
bindkey '^[OA' up-line-or-beginning-search
bindkey '^[OB' down-line-or-beginning-search
bindkey '^[[1;3C' forward-word
bindkey '^[[1;3D' backward-word
bindkey '^X^E' edit-command-line
[[ -x /usr/local/bin/mise ]] && eval "$(/usr/local/bin/mise activate zsh)"
export STARSHIP_CONFIG=/usr/local/share/devbox/starship.toml
eval "$(/usr/local/bin/starship init zsh)"
