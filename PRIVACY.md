# Privacy & Offline Operation

## 100% Offline Runtime

Once installed, V-Business Intelligence operates **offline-first**:
- `vbi` and `./scripts/launch_tui.sh` set `VBI_OFFLINE_ONLY=1`, `HF_HUB_OFFLINE=1`, and `TRANSFORMERS_OFFLINE=1`.
- All LLM inference runs locally via Ollama (`http://127.0.0.1:11434`).
- Embeddings and hybrid RAG (`chromadb` + `rank_bm25`) run locally.
- **No cloud AI APIs, no telemetry, no external CDNs, and no paid AI subscriptions** are used during runtime.

## Installation-Time vs. Runtime Network Usage

- **Installation time (`./install.sh`)**: Downloads Python packages (via `uv`/`pip`) and optionally installs Ollama or downloads `qwen3:8b` if you approve.
- **Normal runtime (`vbi`)**: Runs 100% locally with zero internet access required.

## Where Your Data Lives

All user data is stored locally on your Mac in:
```text
~/Library/Application Support/VBI/
  database/
    vbi.db
    nec_command_center.db
    chroma/
  outputs/
  knowledge_library/
  datasets/
  backups/
  logs/
  manifest.json
```

`vbi uninstall` removes the `~/.local/bin/vbi` launcher and **never deletes** `~/Library/Application Support/VBI/`.
