# Offline Verification Checklist & Diagnostics

> **Important:** Automated checks verify software configuration and simulated socket isolation, **not** physical air-gap behavior. Complete the **Physical Wi-Fi-Off Test** below yourself before competition day.

## 1. Automated Diagnostic Command
```bash
cd ~/V-Business-Intelligence
./scripts/diagnose.sh
```
This verifies:
- All 14 core Python packages import cleanly from `.venv`.
- Local Ollama daemon (`127.0.0.1:11434`) is running.
- `qwen3:8b` and `qwen3:4b` are present locally without downloading.
- `models/embeddings/bge-small-en-v1.5` loads with `local_files_only=True`.
- ChromaDB opens its persistent database (`database/chroma`).
- SQLite passes `PRAGMA integrity_check`.
- `outputs/` is writable.
- UI HTML/JS contains zero external CDN or API URLs.
- Simulated network-isolation test (non-loopback sockets blocked) passes `/api/status` and `/api/knowledge/search`.

## 2. Physical Wi-Fi-Off & Mac Restart Test (Perform Manually)
1. **Disable Wi-Fi** on your MacBook Pro (and unplug any Ethernet/hotspot).
2. **Restart your Mac** completely.
3. Log in and run:
   ```bash
   cd ~/V-Business-Intelligence
   ./scripts/diagnose.sh
   ./scripts/launch.sh
   ```
4. Open `http://127.0.0.1:8000` in your browser.
5. In **NEC Battle Mode**, start a **New Challenge**, run **Stage 1 → Stage 2 → Stage 3 → Stage 4**, approve, and click **Export All Files**.
6. Confirm `.pptx`, `.xlsx`, and `.pdf` download cleanly from `outputs/`.
7. Only after steps 1–6 succeed with Wi-Fi off is physical offline readiness certified.
