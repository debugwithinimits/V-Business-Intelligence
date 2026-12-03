#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

export VBI_OFFLINE_MODE=true
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export ANONYMIZED_TELEMETRY=False

# 1. Ensure Ollama is running locally
if ! curl -s http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  if command -v ollama >/dev/null 2>&1; then
    echo "Starting local Ollama daemon..."
    ollama serve >/tmp/vbi_ollama.log 2>&1 &
    for _ in $(seq 1 15); do
      if curl -s http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
        break
      fi
      sleep 1
    done
  else
    echo "WARNING: 'ollama' binary not found in PATH."
  fi
fi

# 2. Verify local qwen3:8b model
if curl -s http://127.0.0.1:11434/api/tags | grep -q "qwen3:8b"; then
  echo "Ollama Ready: qwen3:8b available."
else
  echo "WARNING: qwen3:8b not found in local Ollama models."
fi

# 3. Verify Microsoft PowerPoint & isolated .venv_ppt_mcp
if [ -d "/Applications/Microsoft PowerPoint.app" ]; then
  echo "Microsoft PowerPoint: Available."
else
  echo "WARNING: /Applications/Microsoft PowerPoint.app not found."
fi

if [ -x ".venv_ppt_mcp/bin/ppt-mcp" ]; then
  echo "PowerPoint MCP (.venv_ppt_mcp): Installed (managed by VBI server)."
else
  echo "WARNING: .venv_ppt_mcp/bin/ppt-mcp not found."
fi

# 4. Verify SQLite integrity before launch
if [ -f "database/vbi.db" ]; then
  .venv/bin/python -c "import sqlite3; c=sqlite3.connect('database/vbi.db'); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'"
fi

echo "Starting V Business Intelligence on http://127.0.0.1:8000 (Offline Mode)..."
exec .venv/bin/uvicorn app.server:app --host 127.0.0.1 --port 8000
