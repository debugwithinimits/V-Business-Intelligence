#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
export VBI_OFFLINE_ONLY=1
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1

if command -v ollama >/dev/null 2>&1; then
  if ! curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Starting local Ollama..."
    nohup ollama serve >/tmp/vbi_ollama.log 2>&1 &
    sleep 2
  fi
fi

exec .venv/bin/python -m tui.app
