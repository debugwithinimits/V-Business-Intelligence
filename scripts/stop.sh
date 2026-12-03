#!/usr/bin/env bash
set -euo pipefail

echo "Stopping V Business Intelligence server..."
pkill -f "uvicorn app.server:app" >/dev/null 2>&1 || true

# Unload active Ollama models cleanly to free unified memory
if curl -s http://127.0.0.1:11434/api/ps >/dev/null 2>&1; then
  cd "$(dirname "$0")/.."
  .venv/bin/python -c "from inference.ollama_client import ollama_client; ollama_client.unload_all_models()" >/dev/null 2>&1 || true
fi

echo "Shutdown complete."
