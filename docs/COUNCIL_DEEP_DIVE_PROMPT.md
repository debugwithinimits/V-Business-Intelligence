FULL-CODEBASE DEEP-DIVE & REPLACEMENT AUDIT — V Business Intelligence (https://github.com/debugwithinimits/V-Business-Intelligence, commit ceb76f1, Mac M5 16GB Unified RAM).

CODEBASE INVENTORY (every module we built/audited):
1. app/server.py (693L): FastAPI + lifespan, no-cache middleware, /ws (origin-checked echo stub, no streaming), 28+ sync REST endpoints (/api/ask, /api/research, /api/startup/*, /api/finance/model, /api/pitch/*, /api/nec/*, /api/knowledge/*, /api/training/*, /api/council/*, /api/hub/*, /api/airllm/*).
2. core/: config.py (Pydantic BaseSettings, OFFLINE_MODE=True, 16GB guards), database.py (300L SQLite WAL, 10 tables; stores council_api_keys JSON in app_settings), resource_manager.py (psutil RAM/disk check + single-workload threading.Lock).
3. inference/: ollama_client.py (sync httpx.Client, _ensure_single_model_loaded unloads other models, _resolve_model fallback), engine_router.py (Ollama default + AirLLM fallback), airllm_adapter.py + merged third_party/airllm/ (lyogavin/airllm v4.0.1 in .venv_airllm with mlx 0.32.5/mlx-lm 0.32.2, subprocess per-call inference, snapshot_download to models/airllm/).
4. retrieval/engine.py + knowledge/chunker.py + document_processing/extractor.py: ChromaDB cosine + in-memory BM25Okapi hybrid search (0.65/0.35), BAAI/bge-small-en-v1.5 local cache, 1200-char/200-overlap chunks, PyMuPDF + Tesseract 5.5.5 OCR, DOCX/CSV/XLSX.
5. finance/engine.py (353L): Deterministic monthly P&L, CAC/LTV/payback/break-even, Worst/Base/Best scenarios, accounting verifier, OpenPyXL live-formula workbook + BarChart.
6. presentations/generator.py (372L): python-pptx dark-slate deck + matplotlib charts + heuristic overflow check, python-docx, LibreOffice headless PDF with PyMuPDF fallback.
7. nec/: engine.py + workflow.py + cases.json (20 cases, 4-stage guided workflow, JSON fence/object extraction, deterministic finance injection, 11-slide export).
8. research/engine.py (question decomposition + multi-query RAG + gap synthesis), agents/startup_lab.py (18 frameworks), training/lab.py (mlx_lm.lora subprocess).
9. council/engine.py (12 providers: Ollama + OpenAI/Gemini/Claude/DeepSeek/Qwen/Perplexity/Grok/Mistral/Kimi/OpenRouter/Groq + Browser-Tab Synthesizer), tools_hub/registry.py (rtk CLI proxy runner, repo indexer, ~/.gemini SKILL.md scanner).
10. ui/: index.html + app.js + styles.css (Vanilla JS SPA, 12 tabs, uses innerHTML in several places).

YOUR COUNCIL TASK (answer concisely & concretely):
1. Top code-level bugs, security risks (e.g., plaintext API keys in SQLite, innerHTML XSS, sync httpx blocking FastAPI event loop), and performance bottlenecks you see in this exact architecture.
2. Concrete architectural upgrades (streaming, async/job queue, persistent AirLLM worker vs subprocess, encrypted secrets, eval/testing).
3. GITHUB REPLACEMENTS AUDIT: For each layer below, should we KEEP our implementation or REPLACE it with a better open-source GitHub repo? Name exact repos & why:
   - Heavy local Mac inference: lyogavin/airllm vs mlx-lm / llama.cpp / vllm-mlx / exo
   - Vector + hybrid RAG: ChromaDB+BM25 vs LanceDB / Qdrant / sqlite-vec
   - Multi-LLM routing: custom council/engine.py vs LiteLLM / LangGraph / OpenRouter
   - Frontend & Deck generation: Vanilla JS + python-pptx vs HTMX/Svelte + Marp/WeasyPrint.