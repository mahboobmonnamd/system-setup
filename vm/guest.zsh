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
autoload -Uz add-zsh-hook
# Use native Zsh prompt escapes: no process per prompt, no untrusted Git
# branch interpolation and no control codes embedded in command output.
PROMPT=$'\n%F{#8c8fa1}────────────────────%f\n%F{#495a78}LINUX VM%f %F{blue}%~%f\n%(?.%F{green}.%F{red})❯%f '
[[ -x /usr/local/bin/mise ]] && eval "$(/usr/local/bin/mise activate zsh)"
