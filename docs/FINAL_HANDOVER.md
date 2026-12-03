# V Business Intelligence — Final Handover

**Project Status:** Competition-Ready (Software & Automated Offline Checks Complete; Physical Wi-Fi-Off Certification Pending User Execution)  
**Directory:** `~/V-Business-Intelligence`  
**Target Hardware:** MacBook Pro (Apple M5, 16 GB Unified Memory)

## Verified Features
- **Local AI Engine**: Ollama (`127.0.0.1:11434`), 8K context, automatic single-model memory protection (`_ensure_single_model_loaded`), no cloud fallback.
- **Knowledge Vault**: 40 indexed documents (329 chunks) in persistent ChromaDB + BM25 hybrid retrieval, local `BAAI/bge-small-en-v1.5` embeddings, Tesseract OCR for scanned PDFs, SHA-256 deduplication.
- **Deep Research**: Sub-question decomposition, local citations, gap detection, and fact vs. assumption separation.
- **Startup Lab**: 18 strategy frameworks (BMC, VPC, TAM/SAM/SOM, SWOT, PESTLE, Porter's 5, GTM, Funding, etc.).
- **Financial Studio**: Deterministic Python P&L, cash flow, CAC/LTV, break-even, scenarios, and live-formula `.xlsx` export with charts.
- **Pitch Studio**: Editable `.pptx` (11-slide executive template + cover), `.docx`, overflow detection, export validation, and offline `.pdf` export (PyMuPDF fallback; LibreOffice optional).
- **NEC Competition Workspace**: Quick-Access bar (`New Challenge`, `Continue Challenge`, `Quick Research`, `Financial Calculator`, `Generate Presentation`, `Export All Files`), 20 practice cases, 15/30/60m timer, and 4-stage editable/approvable workflow.
- **Training Lab**: Apple Silicon MLX-LM LoRA pipeline with automatic Ollama unloading.

## Model Recommendations (16 GB M5)
- **Default (`qwen3:8b`)**: Best reasoning quality for 30–60 min NEC cases and Deep Research (~9.7 GB total system RAM).
- **Fast Fallback (`qwen3:4b`)**: Faster response for 15-min timed sprints or when other heavy apps are open (~7.8 GB total system RAM).
- Never run Ollama inference and MLX training simultaneously. Close unnecessary background apps (browsers, Docker, etc.) before competition use.

## Exact Commands
- **Launch**: `cd ~/V-Business-Intelligence && ./scripts/launch.sh` (then open `http://127.0.0.1:8000`)
- **Diagnose**: `cd ~/V-Business-Intelligence && ./scripts/diagnose.sh`
- **Backup**: `cd ~/V-Business-Intelligence && ./scripts/backup.sh`
- **Shut Down**: `cd ~/V-Business-Intelligence && ./scripts/stop.sh`

## Physical Offline Checklist (Perform Yourself)
1. Run `./scripts/stop.sh` to stop V.
2. Disable Wi-Fi on your MacBook Pro (and disconnect any Ethernet/hotspot).
3. Restart your Mac completely.
4. Run `cd ~/V-Business-Intelligence && ./scripts/launch.sh`.
5. In **Ask V**, ask a question using local knowledge.
6. Run **Deep Research** on a business topic.
7. Complete an **NEC Challenge** through Stages 1–4.
8. Click **Export All Files** to generate `.pptx`, `.xlsx`, and `.pdf`.
9. Open the generated files in `outputs/` to confirm formatting.

## Known Limitations
- LibreOffice cask download timed out on upstream servers; PDF export uses the built-in PyMuPDF renderer cleanly offline.
- Physical Wi-Fi-off + post-reboot certification cannot be executed by software alone and requires your manual run of steps 1–9 above.

## Backup Location
- Latest verified archive: `backups/vbi_backup_20261203_233234.tar.gz` (3.0 MB; includes `database/`, `knowledge_library/`, `datasets/`, `outputs/`, `nec/cases.json`, `core/config.py`, `requirements.txt`, `pyproject.toml`, `scripts/`, `docs/`). Models (`.venv/`, Ollama blobs, `models/`) are excluded to avoid duplicating multi-GB weights.
