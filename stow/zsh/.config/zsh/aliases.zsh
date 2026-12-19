# Aliases & small functions — NEW names only. Standard commands (ls, cat,
# grep, find, du, df) are never shadowed: pasted snippets and agent-run
# commands must behave exactly as on any machine.

# --- Navigation ------------------------------------------------------------
alias ..='cd ..'
alias ...='cd ../..'
alias ....='cd ../../..'

# --- eza views (ls itself stays untouched) ---------------------------------
if (( $+commands[eza] )); then
alias ll='eza -la --icons --group-directories-first --git'  # long + hidden + git
alias la='eza -a --icons --group-directories-first'         # all, short
alias lt='eza --tree --level=2 --icons'                     # tree, 2 levels
alias lta='eza --tree --level=2 --icons -a'                 # tree + hidden
else
  alias ll='ls -la'
  alias la='ls -a'
  (( ! $+commands[tree] )) || alias lt='tree -L 2'
  (( ! $+commands[tree] )) || alias lta='tree -a -L 2'
fi

# --- Pretty printers (own names) -------------------------------------------
alias json='jq .'
alias yaml='yq .'

# --- TUIs ------------------------------------------------------------------
alias lg='lazygit'
alias lzd='lazydocker'

# --- Herdr sessions (Linux guest only) ------------------------------------
if [[ $OSTYPE != darwin* ]]; then
  # Agent multiplexer. Named sessions mirror tn/ta/tl/tk:
  #   hn work  → herdr --session work   (create or attach)
  #   ha work  → herdr session attach work
  #   hl       → list · hk work → stop · hksv → stop server
  #   hr       → default attach, or fzf picker when multiple sessions exist
  # hr is a function in functions.zsh (picker); other shortcuts stay aliases.
  alias hn='herdr --session'              # hn agents       → create/attach named
  alias ha='herdr session attach'         # ha agents       → attach by name
  alias hl='herdr session list'           # list named sessions
  alias hk='herdr session stop'           # hk agents       → stop session (panes quit)
  alias hkd='herdr session delete'        # hkd agents      → delete session state
  alias hksv='herdr server stop'          # stop server (all panes; ≈ tksv)
  alias hrs='herdr server'                # server subcommands
  alias hrr='herdr server reload-config'  # after editing ~/.config/herdr/config.toml
  alias herdrconf='$EDITOR ~/.config/herdr/config.toml'


fi

# --- Git (gst/gco/glog are not system commands, safe as new names) ---------
alias gst='git status -sb'
alias gco='git checkout'
alias glog="git log --graph --pretty=format:'%C(red)%h%Creset -%C(yellow)%d%Creset %s %Cgreen(%cr) %C(bold blue)<%an>%Creset' --abbrev-commit"
# Git already configures pull.rebase on the Mac. Keep the guest shortcut.
[[ $OSTYPE == darwin* ]] || alias gplr='git pull --rebase'
alias gprune='git remote prune origin'
alias gbr='git branch --sort=-committerdate'
alias gcontrib='git shortlog -sn'

# --- Kubernetes ------------------------------------------------------------
# `k` = kubecolor (colored kubectl wrapper, same args). Plain kubectl stays
# untouched for scripts/pasted commands.
if [[ $OSTYPE == darwin* ]]; then
  if (( $+commands[kubecolor] )); then
    alias k='kubecolor'
    compdef kubecolor=kubectl 2>/dev/null
    compdef k=kubectl 2>/dev/null
  elif (( $+commands[kubectl] )); then
    alias k='kubectl'
    compdef k=kubectl 2>/dev/null
  fi
else
  alias k='kubecolor'
  compdef kubecolor=kubectl 2>/dev/null
  compdef k=kubectl 2>/dev/null
fi

# Config / context (who am I talking to?)
alias kcc='k config current-context'                         # current context name
alias kgctx='k config get-contexts'                          # list contexts
alias kuc='k config use-context'                             # kuc my-cluster
alias kns='k config set-context --current --namespace'       # kns default
alias kgns='k config view --minify -o jsonpath="{..namespace}"'  # current ns
alias kgc='k config view --minify'                           # active kubeconfig slice

# Common get / describe / logs / apply
alias kg='k get'
alias kgp='k get pods'
alias kgpa='k get pods -A'
alias kgs='k get svc'
alias kgd='k get deploy'
alias kgn='k get nodes'
alias kd='k describe'
alias kdp='k describe pod'
alias kl='k logs'
alias klf='k logs -f'
alias kaf='k apply -f'
alias kdel='k delete'
alias kex='k exec -it'

# --- Config shortcuts ------------------------------------------------------
alias reload='exec zsh'                       # apply config edits
alias zshconfig='$EDITOR ~/.zshrc'
alias aliasconfig='$EDITOR ~/.config/zsh/aliases.zsh'
[[ $OSTYPE == darwin* ]] || alias envConfig='$EDITOR ~/.config/zsh/env.local.zsh'
# Extra git helpers live in functions.zsh; fzf-git provides Mac Git pickers.

# Isolated guest shortcuts (run from the host terminal).
if [[ $OSTYPE == darwin* ]]; then
alias devshell='devctl shell'
alias devstatus='devctl status'
alias devlist='LIMA_HOME="$HOME/.devbox/lima" limactl list'
alias devup='devctl up'
alias devqualify='devctl qualify'
fi
alias functionconfig='$EDITOR ~/.config/zsh/functions.zsh'
alias exportconfig='$EDITOR ~/.config/zsh/exports.zsh'
