#!/usr/bin/env bash
# Native Mac only. Never install into the guest or trust a project config.
set -euo pipefail

mode="${1:-}"
case "$mode" in
  install|check) ;;
  *) echo "Usage: bash scripts/native_runtimes.sh install [rust node go python zig flutter java] | check" >&2; exit 2 ;;
esac
shift
if [[ $mode == check && $# != 0 ]]; then
  echo "check verifies all legacy runtimes; use check-profile for package inventory." >&2
  exit 2
fi
if [[ $# == 0 ]]; then set -- rust node go python zig flutter java; fi
want_rust=0
want_mise=0
for runtime in "$@"; do
  case "$runtime" in
    rust) want_rust=1 ;;
    node|go|python|zig|flutter|java) want_mise=1 ;;
    *) echo "Unknown runtime: $runtime" >&2; exit 2 ;;
  esac
done
# Check mode verifies only what is configured; Rust is optional like the others.
if [[ $mode == check ]]; then want_rust=0; fi
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo "Native development provisioning requires Apple Silicon macOS." >&2
  exit 1
fi
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Install Xcode Command Line Tools: xcode-select --install" >&2
  exit 1
fi
if (( want_mise )); then
  command -v mise >/dev/null || { echo "mise missing; install the selected runtime tooling" >&2; exit 1; }
fi
if (( want_rust )); then
  rustup_bin="$(brew --prefix rustup)/bin"
  export PATH="$rustup_bin:$PATH"
  command -v rustup >/dev/null || { echo "rustup missing; install the selected runtime tooling" >&2; exit 1; }
fi

# A neutral working directory avoids project-local configuration and overrides.
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"
unset RUSTUP_TOOLCHAIN MISE_NODE_VERSION MISE_GO_VERSION MISE_PYTHON_VERSION MISE_ZIG_VERSION MISE_FLUTTER_VERSION MISE_JAVA_VERSION
default_rust() {
  command -v rustup >/dev/null || return 0
  rustup toolchain list | awk '/[(, ]default[),]/ { print $1 }'
}
configured() {
  mise ls --global --current --no-header "$1"
}

if [[ $mode == install ]]; then
  # No replacement of an existing default toolchain or explicit mise request.
  if (( want_rust )); then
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
  fi
  for tool in "$@"; do
    case "$tool" in
      node) request=node@24 ;;
      go) request=go@latest ;;
      python) request=python@3.13 ;;
      zig) request=zig@latest ;;
      flutter) request=flutter@latest ;;
      java) request=java@temurin-25 ;;
      rust) continue ;;
    esac
    existing=$(configured "$tool")
    if [[ -z $existing ]]; then
      mise use --global "$request"
    else
      mise install "$tool"
    fi
  done
  echo "Selected native toolchains installed. Open a new Zsh shell; check selected versions."
  exit 0
fi

# Homebrew rustup is keg-only: find it even when the shell has not added it to PATH.
rustup_keg="${HOMEBREW_PREFIX:-/opt/homebrew}/opt/rustup/bin"
[[ ! -x "$rustup_keg/rustup" ]] || PATH="$rustup_keg:$PATH"
toolchain=$(default_rust)
ready=()
[[ -z $toolchain ]] || ready+=(rust)
for tool in node go python zig flutter java; do
  existing=$(configured "$tool")
  [[ -n $existing ]] || continue  # only the runtimes this machine selected are checked
  missing=$(mise ls --global --current --missing --no-header "$tool")
  [[ -z $missing ]] || { echo "$tool not installed; run make setup (TOOLS=$tool)" >&2; exit 1; }
  ready+=("$tool")
done
(( ${#ready[@]} )) || { echo "No runtime configured; run make setup with a language tool (for example TOOLS=node or TOOLS=rust)" >&2; exit 1; }
has() { [[ " ${ready[*]} " == *" $1 "* ]]; }
# Build helpers come with some profiles only (native tools, Python); check the ones installed.
for tool in cmake pkg-config uv; do
  if command -v "$tool" >/dev/null 2>&1; then "$tool" --version; fi
done
if has rust; then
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
fi
if has node; then
  mise exec -- node --version
  mise exec -- npm --version
  [[ $(mise exec -- node -e 'console.log("node-ok")') == node-ok ]]
fi
if has go; then
  mise exec -- go version
  printf 'package main\nimport "fmt"\nfunc main() { fmt.Println("go-ok") }\n' > main.go
  GOTOOLCHAIN=local mise exec -- go build -o go-smoke main.go
  [[ $(./go-smoke) == go-ok ]]
fi
if has python; then
  mise exec -- python --version
  [[ $(mise exec -- python -c 'print("python-ok")') == python-ok ]]
fi
if has zig; then
  mise exec -- zig version
  printf 'const std = @import("std");\npub fn main() void { std.debug.print("zig-ok\\n", .{}); }\n' > hello.zig
  [[ $(mise exec -- sh -c 'zig run hello.zig 2>&1') == zig-ok ]]
fi
if has flutter; then
  mise exec -- flutter --version
fi
if has java; then
  mise exec -- java -version
  printf 'public class Hello { public static void main(String[] a) { System.out.println("java-ok"); } }\n' > Hello.java
  mise exec -- javac Hello.java
  [[ $(mise exec -- java -cp . Hello) == java-ok ]]
fi
echo "Native development smoke tests passed."
