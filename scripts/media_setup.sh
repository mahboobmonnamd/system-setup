#!/usr/bin/env bash
# Native Mac only. Safe, idempotent setup for the AI video profile (HyperFrames).
# Usage: bash scripts/media_setup.sh [voice] [video]
set -euo pipefail

if (( $# == 0 )); then
  echo "Usage: bash scripts/media_setup.sh [voice] [video]" >&2
  exit 2
fi
for step in "$@"; do
  case "$step" in
    voice|video) ;;
    *) echo "Unknown setup step: $step (use voice or video)" >&2; exit 2 ;;
  esac
done
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo "Media setup requires Apple Silicon macOS." >&2
  exit 1
fi

# HyperFrames reports usage by default; this script never opts anyone in.
export HYPERFRAMES_NO_TELEMETRY=1
venv="$HOME/.venvs/kokoro"
parakeet="$HOME/.cache/hyperframes/parakeet/parakeet-tdt-0.6b-v3-int8"

# A neutral working directory avoids project-local configuration.
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"

setup_voice() {
  command -v uv >/dev/null || { echo "uv missing; install the voice tools first" >&2; return 1; }
  if [[ -x $venv/bin/python ]]; then
    echo "Kokoro environment present: $venv"
  else
    echo "Creating Kokoro environment (Python 3.13): $venv"
    uv venv --python 3.13 "$venv"
  fi
  if "$venv/bin/python" -c 'import kokoro_onnx, soundfile' >/dev/null 2>&1; then
    echo "kokoro-onnx and soundfile present"
  else
    echo "Installing kokoro-onnx and soundfile"
    VIRTUAL_ENV="$venv" uv pip install kokoro-onnx soundfile
  fi
  echo "HyperFrames finds it through HYPERFRAMES_PYTHON (set by the curated Zsh)."
}

setup_video() {
  command -v mise >/dev/null || { echo "mise missing; install the video tools first" >&2; return 1; }
  if [[ -d $parakeet ]]; then
    echo "Parakeet model present"
  else
    echo "Installing the Parakeet transcription model (about 650 MB)"
    mise exec node -- npx --yes hyperframes models install parakeet
  fi
  if command -v claude >/dev/null || command -v codex >/dev/null; then
    echo "Installing HyperFrames skills for the installed coding agents"
    mise exec node -- npx --yes hyperframes skills update
  else
    echo "Claude Code and Codex not found; later run: npx hyperframes skills update"
  fi
}

for step in "$@"; do
  "setup_$step"
done
