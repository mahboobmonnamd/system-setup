# Environment exports — sourced from ~/.zshrc after Homebrew shellenv.
# Keep secrets and machine overrides in env.local.zsh (gitignored).

# --- Editors -----------------------------------------------------------------
if command -v nvim >/dev/null 2>&1; then
  export EDITOR="${EDITOR:-nvim}"
else
  export EDITOR="${EDITOR:-vi}"
fi
export VISUAL="${VISUAL:-$EDITOR}"

# --- Theme / colors (Catppuccin Latte — light) -------------------------------
# bat: built-in light theme matches the Latte terminal background
export BAT_THEME="${BAT_THEME:-GitHub}"

# LS_COLORS for completion lists / eza / fd (vivid when available)
if [[ $OSTYPE == darwin* && -n ${LS_COLORS-} ]]; then
  : # Reuse the inherited palette rather than generating it per shell.
elif command -v vivid >/dev/null 2>&1; then
  export LS_COLORS="$(vivid generate catppuccin-latte)"
else
  # Fallback LS_COLORS tuned for light backgrounds
  export LS_COLORS='rs=0:di=01;34:ln=01;36:mh=00:pi=40;33:so=01;35:do=01;35:bd=40;33;01:cd=40;33;01:or=40;31;01:mi=00:su=37;41:sg=30;43:ca=00:tw=30;42:ow=34;42:st=37;44:ex=01;32:*.tar=01;31:*.tgz=01;31:*.zip=01;31:*.gz=01;31:*.bz2=01;31:*.xz=01;31:*.7z=01;31:*.rar=01;31:*.jpg=01;35:*.jpeg=01;35:*.gif=01;35:*.png=01;35:*.svg=01;35:*.mp4=01;35:*.mkv=01;35:*.webm=01;35:*.mp3=00;36:*.flac=00;36:*.wav=00;36:'
fi

# BSD ls colors (macOS) — only matters if you call /bin/ls directly
[[ $OSTYPE != darwin* ]] || export LSCOLORS='ExGxFxdaCxDaDahbadacec'

# eza metadata tones (dates/sizes stay muted on light bg)
export EZA_COLORS='da=38;5;245:sb=38;5;245:sn=38;5;245:uu=38;5;245:un=38;5;245:gu=38;5;245:gn=38;5;245'

# Autosuggestions: distinctive ANSI blue and underline on light terminals.
export ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=blue,underline'

# Optional ripgrep config (create ~/.config/ripgrep/config if you want one)
[[ -f "$HOME/.config/ripgrep/config" ]] && export RIPGREP_CONFIG_PATH="$HOME/.config/ripgrep/config"

# --- Managed Lima guest (Mac) ----------------------------------------------
# Lets plain `limactl list` see the guest under ~/.devbox/lima. devctl ignores
# this and sets its own environment; keep using devctl to start and stop it.
if [[ $OSTYPE == darwin* && -z ${LIMA_HOME-} && -d $HOME/.devbox/lima ]]; then
  export LIMA_HOME="$HOME/.devbox/lima"
fi

# --- PATH --------------------------------------------------------------------
# Rust: brew's rustup is keg-only — its rustc/cargo proxies live here
[[ -n "$HOMEBREW_PREFIX" && -d "$HOMEBREW_PREFIX/opt/rustup/bin" ]] && export PATH="$PATH:$HOMEBREW_PREFIX/opt/rustup/bin"
# `cargo install` binaries land here
[[ -d "$HOME/.cargo/bin" ]] && export PATH="$HOME/.cargo/bin:$PATH"
[[ -d "$HOME/.local/bin" ]] && export PATH="$HOME/.local/bin:$PATH"

# libpq client tools (psql) when installed via brew
[[ -n "$HOMEBREW_PREFIX" && -d "$HOMEBREW_PREFIX/opt/libpq/bin" ]] && export PATH="$PATH:$HOMEBREW_PREFIX/opt/libpq/bin"

# Go binaries: avoid spawning Go at Mac shell startup, including for custom
# go env -w settings. Environment variables take precedence over GOENV.
if [[ $OSTYPE == darwin* ]]; then
  _setup_goenv="${GOENV:-$HOME/Library/Application Support/go/env}"
  _setup_gopath=${GOPATH-}
  _setup_gobin=${GOBIN-}
  if [[ $_setup_goenv != off && -r $_setup_goenv ]]; then
    while IFS= read -r _setup_line || [[ -n $_setup_line ]]; do
      case $_setup_line in
        GOPATH=*) [[ -n $_setup_gopath ]] || _setup_gopath=${_setup_line#GOPATH=} ;;
        GOBIN=*) [[ -n $_setup_gobin ]] || _setup_gobin=${_setup_line#GOBIN=} ;;
      esac
    done < "$_setup_goenv"
  fi
  _setup_gopath=${_setup_gopath:-$HOME/go}
  _setup_gobin=${_setup_gobin:-${_setup_gopath%%:*}/bin}
  [[ ! -d $_setup_gobin ]] || path+=("$_setup_gobin")
  unset _setup_goenv _setup_gopath _setup_gobin _setup_line
elif command -v go >/dev/null 2>&1; then
  _gopath="$(go env GOPATH 2>/dev/null)"
  [[ -n "$_gopath" && -d "$_gopath/bin" ]] && export PATH="$PATH:$_gopath/bin"
  unset _gopath
fi

# HyperFrames voiceover (Kokoro) finds its Python here when the AI video setup created it.
[[ ! -x "$HOME/.venvs/kokoro/bin/python" ]] || export HYPERFRAMES_PYTHON="$HOME/.venvs/kokoro/bin/python"
