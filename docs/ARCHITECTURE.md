# V Business Intelligence — Architecture & Offline Guide

## Hardware Target
- Apple Silicon MacBook Pro (M5, 16 GB Unified Memory)
- 100% Local & Offline-First (No cloud APIs, no telemetry, no external network fallback)

## Directory Layout
- `app/`: FastAPI server (`server.py`)
- `core/`: Config, SQLite persistence (`vbi.db`), 16 GB resource & memory manager
- `inference/`: Local Ollama REST client (`127.0.0.1:11434`) with model load/unload & benchmarking
- `document_processing/`: PDF (+ Tesseract OCR fallback), DOCX, TXT, MD, CSV, XLSX extractors
- `knowledge/` & `retrieval/`: Chunking, SHA-256 deduplication, ChromaDB + BM25 hybrid retrieval
- `research/`: Multi-step Deep Research engine with local citations & fact/assumption separation
- `agents/`: Startup Lab (18 strategy frameworks)
- `finance/`: Deterministic Python P&L, unit economics, scenarios, & live-formula `.xlsx` exporter
- `presentations/`: Editable `.pptx` / `.docx` builder, overflow detector, & LibreOffice `.pdf` exporter
- `nec/`: NEC Battle Mode with 20 practice cases, 15/30/60m timer, & full submission generator
- `training/`: MLX-LM LoRA fine-tuning lab (auto-unloads Ollama before training)
- `ui/`: Self-contained dark-first web workstation (no external CDNs)
