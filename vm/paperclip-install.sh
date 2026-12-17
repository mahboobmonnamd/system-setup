#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $(id -un) == paperclip && $HOME == /home/paperclip ]] || exit 1
mkdir -p "$HOME/.local"/{bin,state} "$HOME/Developer"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
node='node-v24.24.0-linux-arm64'
if [[ ! -x $HOME/.local/node/bin/node ]]; then
  [[ ! -e $HOME/.local/node ]] || { echo 'Partial Node installation; inspect manually.' >&2; exit 1; }
  curl --fail --location --proto '=https' --tlsv1.2 -o "$node.tar.xz" "https://nodejs.org/dist/v24.24.0/$node.tar.xz"
  printf '%s  %s.tar.xz\n' 1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31 "$node" | sha256sum -c -
  tar -xJf "$node.tar.xz"
  mv "$node" "$HOME/.local/node"
fi
export PATH="$HOME/.local/node/bin:$PATH"
[[ $(node --version) == v24.24.0 ]]
npm install --global --prefix "$HOME/.local/npm" --registry=https://registry.npmjs.org \
  paperclipai@2026.1214.0 @anthropic-ai/claude-code@2.1.332 @openai/codex@0.174.0
# Shared non-blocking lease for normal adapter commands; not a sandbox against a
# malicious guest user who can execute arbitrary binaries.
for agent in claude codex; do
  cat > "$HOME/.local/bin/$agent" <<WRAPPER
#!/bin/bash
exec /usr/bin/flock -n -E 75 "\$HOME/.local/state/paperclip-agent.lock" "\$HOME/.local/npm/bin/$agent" "\$@"
WRAPPER
  chmod 0700 "$HOME/.local/bin/$agent"
done
if [[ ! -x $HOME/.cargo/bin/rustup ]]; then
  curl --fail --location --proto '=https' --tlsv1.2 -O https://static.rust-lang.org/rustup/dist/aarch64-unknown-linux-gnu/rustup-init
  curl --fail --location --proto '=https' --tlsv1.2 -O https://static.rust-lang.org/rustup/dist/aarch64-unknown-linux-gnu/rustup-init.sha256
  sha256sum -c rustup-init.sha256
  chmod 0700 rustup-init
  ./rustup-init -y --no-modify-path --profile minimal --default-toolchain stable
fi
"$HOME/.local/npm/bin/paperclipai" --version
# No login, onboarding, company creation or services here.
