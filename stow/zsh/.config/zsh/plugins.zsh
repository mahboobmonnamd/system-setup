# Linux uses distribution packages; never download plugins on shell startup.
if [[ $OSTYPE == linux* ]]; then
  [[ ! -r /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh ]] || source /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh
  # Highlighting is loaded at the end of .zshrc on Linux.
  return 0
fi

# macOS: load only local, package-managed plugins after completion and fzf.
# Homebrew installation and the pinned fzf-git download happen in make setup or make configure.
_setup_brew=${HOMEBREW_PREFIX:-/opt/homebrew}
_setup_fzf_git=${XDG_DATA_HOME:-$HOME/.local/share}/system-setup/fzf-git.sh

# fzf-tab must start after compinit and fzf's Tab binding, but before
# autosuggestions and syntax highlighting wrap the line editor widgets.
if (( $+commands[fzf] )); then
  [[ ! -r "$_setup_brew/opt/fzf-tab/share/fzf-tab/fzf-tab.zsh" ]] || source "$_setup_brew/opt/fzf-tab/share/fzf-tab/fzf-tab.zsh"
  [[ ! -r "$_setup_fzf_git" ]] || source "$_setup_fzf_git"
fi
[[ ! -r "$_setup_brew/share/zsh-you-should-use/you-should-use.plugin.zsh" ]] || source "$_setup_brew/share/zsh-you-should-use/you-should-use.plugin.zsh"
[[ ! -r "$_setup_brew/share/zsh-autosuggestions/zsh-autosuggestions.zsh" ]] || source "$_setup_brew/share/zsh-autosuggestions/zsh-autosuggestions.zsh"
unset _setup_brew _setup_fzf_git
# Syntax highlighting is loaded last in .zshrc.
