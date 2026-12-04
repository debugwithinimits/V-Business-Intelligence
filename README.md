# V-Business Intelligence (VBI) — Terminal Edition

**Version:** 1.0.0  
**Platform:** macOS (Apple Silicon tested; Intel Macs untested)  
**Interface:** Interactive Textual Terminal UI (`vbi`) with FastAPI Browser UI fallback (`vbi web`)  
**AI Runtime:** 100% Offline Local Ollama + Qwen3

V-Business Intelligence is an offline-first business strategy, financial modeling, research, presentation design, and E-Cell / NEC competition workstation built for Mac.

## Key Capabilities

1. **AI Presentation Creator & Conversational Editor**: Natural-language slide planning, local design intelligence, PPTX/PDF export, and desktop Microsoft PowerPoint MCP integration (with `python-pptx` offline fallback).
2. **Local Template Library**: Searchable offline catalog of presentation templates, custom `.pptx`/`.potx`/`.thmx` import, and quality/visual inspection.
3. **Deep Research**: Local RAG over your Knowledge Vault with structured Markdown & DOCX reports and inline citations.
4. **Financial Studio & Reality Engine**: Deterministic P&L, unit economics, 4-scenario stress testing, sensitivity analysis, 5-strategy decision matrix, and Excel (`.xlsx`) export.
5. **Startup Lab**: Offline venture ideation, GTM, revenue modeling, and pitch structuring.
6. **Knowledge Vault**: Local hybrid BM25 + ChromaDB retrieval across PDF, DOCX, PPTX, Markdown, CSV, and XLSX files.
7. **NEC Battle Mode & NEC Command Center**: Timed 20-case practice, 4-stage workflows, 15–20 member team intelligence with persistent role rotation, E-Cell operations & crisis simulator, historical-practice arena formats, Judge Simulator, multi-round Finals Simulator with restriction transparency, provenance-tagged NEC Vault, and performance dashboard.
8. **MLX Training Lab**: Local LoRA fine-tuning on Apple Silicon (`arm64`).

## Quick Start (macOS Apple Silicon)

```bash
git clone <YOUR_GITHUB_REPO_URL>
cd V-Business-Intelligence
./install.sh
vbi
```

See [INSTALL.md](INSTALL.md) for prerequisites and [FIRST_RUN.md](FIRST_RUN.md) for your first presentation walkthrough.

## License

No license has been selected yet. All rights remain with the project owner until a license is chosen.
