#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
echo "=== V Business Intelligence — Reproducible Setup ==="

if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv..."
  brew install uv
fi

uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt

echo "Downloading local embedding model (BAAI/bge-small-en-v1.5)..."
.venv/bin/python -c "from sentence_transformers import SentenceTransformer; m = SentenceTransformer('BAAI/bge-small-en-v1.5'); m.save('models/embeddings/bge-small-en-v1.5')"

echo "Pulling local Ollama models..."
ollama pull qwen3:8b
ollama pull qwen3:4b

echo "Setup complete! Run ./scripts/launch.sh to start V Business Intelligence."
