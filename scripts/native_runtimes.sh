#!/usr/bin/env bash
# Native Mac only. Never install into the guest or trust a project config.
set -euo pipefail

mode="${1:-}"
case "$mode" in
  install|check) ;;
  *) echo "Usage: bash scripts/native_runtimes.sh install|check" >&2; exit 2 ;;
esac
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo "Native development provisioning requires Apple Silicon macOS." >&2
  exit 1
fi
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Install Xcode Command Line Tools: xcode-select --install" >&2
  exit 1
fi
command -v mise >/dev/null || { echo "mise missing; run make dev" >&2; exit 1; }
rustup_bin="$(brew --prefix rustup)/bin"
export PATH="$rustup_bin:$PATH"
command -v rustup >/dev/null || { echo "rustup missing; run make dev" >&2; exit 1; }

# A neutral working directory avoids project-local configuration and overrides.
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"
unset RUSTUP_TOOLCHAIN MISE_NODE_VERSION MISE_GO_VERSION MISE_PYTHON_VERSION
default_rust() {
  rustup toolchain list | awk '/[(, ]default[),]/ { print $1 }'
}
configured() {
  mise ls --global --current --no-header "$1"
}

if [[ $mode == install ]]; then
  # No replacement of an existing default toolchain or explicit mise request.
  toolchain=$(default_rust)
  if [[ -z $toolchain ]]; then
    # The Rustup executable is managed separately from the toolchain.
    rustup toolchain install stable --profile minimal --component clippy --component rustfmt --no-self-update
    rustup default stable
    toolchain=$(default_rust)
  fi
  [[ -n $toolchain ]] || { echo "No Rust default toolchain configured" >&2; exit 1; }
  # Add missing standard developer components without changing the user's version.
  rustup component add --toolchain "$toolchain" clippy rustfmt
  for request in node@24 go@latest python@3.13; do
    tool="${request%@*}"
    existing=$(configured "$tool")
    if [[ -z $existing ]]; then
      mise use --global "$request"
    else
      mise install "$tool"
    fi
  done
  echo "Native toolchains installed. Open a new Zsh shell; run make dev-check."
  exit 0
fi

toolchain=$(default_rust)
[[ -n $toolchain ]] || { echo "No Rust default; run make dev" >&2; exit 1; }
for tool in node go python; do
  existing=$(configured "$tool")
  [[ -n $existing ]] || { echo "$tool not configured; run make dev" >&2; exit 1; }
  missing=$(mise ls --global --current --missing --no-header "$tool")
  [[ -z $missing ]] || { echo "$tool not installed; run make dev" >&2; exit 1; }
done
for tool in cmake pkg-config uv; do
  "$tool" --version
done
rustup run "$toolchain" rustc --version
rustup run "$toolchain" cargo --version
rustup run "$toolchain" cargo clippy --version
rustup run "$toolchain" cargo fmt --version
host=$(rustup run "$toolchain" rustc -vV | awk '/^host:/ { print $2 }')
[[ $host == aarch64-apple-darwin ]] || { echo "Unexpected Rust host: $host" >&2; exit 1; }
mkdir -p src
printf '[package]\nname = "native-smoke"\nversion = "0.1.0"\nedition = "2021"\n' > Cargo.toml
printf 'fn main() { println!("rust-ok"); }\n' > src/main.rs
[[ $(rustup run "$toolchain" cargo run --offline --quiet) == rust-ok ]]
mise exec -- node --version
mise exec -- npm --version
[[ $(mise exec -- node -e 'console.log("node-ok")') == node-ok ]]
mise exec -- go version
printf 'package main\nimport "fmt"\nfunc main() { fmt.Println("go-ok") }\n' > main.go
GOTOOLCHAIN=local mise exec -- go build -o go-smoke main.go
[[ $(./go-smoke) == go-ok ]]
mise exec -- python --version
[[ $(mise exec -- python -c 'print("python-ok")') == python-ok ]]
echo "Native development smoke tests passed."
