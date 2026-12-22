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
# DO_NOT_TRACK also covers the skills CLI that HyperFrames runs.
export HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1
# The version setup runs (the guide's own commands stay unpinned). Node 24 matches native_runtimes.sh and
# satisfies HyperFrames' Node 22.19 minimum whatever the user's global Node is; mise installs it on demand.
HYPERFRAMES_VERSION=0.10.60
venv="$HOME/.venvs/kokoro"

hyperframes() { mise exec node@24 -- npx --yes "hyperframes@$HYPERFRAMES_VERSION" "$@"; }

# A neutral working directory avoids project-local configuration.
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"

setup_voice() {
  command -v uv >/dev/null || { echo "uv missing; install the voice tools first" >&2; return 1; }
  if "$venv/bin/python" -c '' >/dev/null 2>&1; then
    echo "Kokoro environment present: $venv"
  else
    # Also rebuilds a broken one (python link left dangling by a Python upgrade, or an interrupted creation).
    echo "Creating Kokoro environment (Python 3.13): $venv"
    uv venv --managed-python --python 3.13 --clear "$venv"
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
  # Idempotent upstream: it checks the files' size and checksum, so a partial download is finished.
  echo "Installing the Parakeet transcription model if needed (about 650 MB)"
  hyperframes models install parakeet
  if [[ ${HYPERFRAMES_SKIP_SKILLS:-} == 1 ]]; then
    echo "HYPERFRAMES_SKIP_SKILLS=1: leaving the HyperFrames skills alone"
  elif [[ -f $HOME/.claude/skills/hyperframes/SKILL.md || -f $HOME/.agents/skills/hyperframes/SKILL.md ]]; then
    echo "HyperFrames skills present; refresh them with: npx hyperframes skills update"
  elif [[ -d $HOME/.claude || -d $HOME/.codex ]]; then
    echo "Installing HyperFrames skills for your coding agents"
    hyperframes skills update
  else
    echo "Open Claude Code (or Codex) once, then run: npx hyperframes skills update"
  fi
}

for step in "$@"; do
  "setup_$step"
done
