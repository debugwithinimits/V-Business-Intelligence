#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

export VBI_OFFLINE_MODE=true
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export ANONYMIZED_TELEMETRY=False

# Ensure Ollama is running locally
if ! curl -s http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "Starting local Ollama daemon..."
  ollama serve >/tmp/vbi_ollama.log 2>&1 &
  sleep 2
fi

# Verify SQLite integrity before launch
if [ -f "database/vbi.db" ]; then
  .venv/bin/python -c "import sqlite3; c=sqlite3.connect('database/vbi.db'); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'"
fi

echo "Starting V Business Intelligence on http://127.0.0.1:8000 (Offline Mode)..."
exec .venv/bin/uvicorn app.server:app --host 127.0.0.1 --port 8000
