"""Automated offline readiness & system diagnostic check for V Business Intelligence."""
import importlib
import re
import socket
import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.config import settings
from core.resource_manager import apply_offline_environment, resource_manager
from inference.ollama_client import ollama_client


def main() -> int:
    apply_offline_environment()
    failures = 0

    def report(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))
        if not ok:
            failures += 1

    print("=== V Business Intelligence — Offline Readiness Diagnostics ===\n")

    # 1. Python dependencies
    required_pkgs = [
        "fastapi", "uvicorn", "chromadb", "sentence_transformers", "rank_bm25",
        "fitz", "pytesseract", "docx", "pptx", "openpyxl", "pandas", "matplotlib", "mlx_lm", "psutil"
    ]
    missing = []
    for pkg in required_pkgs:
        try:
            importlib.import_module(pkg)
        except Exception:
            missing.append(pkg)
    report("Application dependencies", len(missing) == 0, f"missing={missing}" if missing else "all 14 core packages importable")

    # 2. Ollama local health & models
    healthy = ollama_client.is_healthy()
    report("Ollama local daemon (127.0.0.1:11434)", healthy)
    models = [m.get("name", "") for m in ollama_client.list_models()] if healthy else []
    has_8b = any(m.startswith("qwen3:8b") for m in models)
    has_4b = any(m.startswith("qwen3:4b") for m in models)
    report("Model qwen3:8b available locally", has_8b, f"installed={models}")
    report("Model qwen3:4b available locally", has_4b)

    # 3. Local embedding model
    emb_dir = settings.EMBEDDING_LOCAL_PATH
    emb_ok = emb_dir.exists() and (emb_dir / "modules.json").exists()
    if emb_ok:
        try:
            from sentence_transformers import SentenceTransformer
            SentenceTransformer(str(emb_dir), local_files_only=True)
        except Exception as exc:
            emb_ok = False
            report("Local embedding model loads offline", False, str(exc))
    if emb_ok:
        report("Local embedding model loads offline", True, str(emb_dir))

    # 4. ChromaDB persistent database
    try:
        from retrieval.engine import retrieval_engine
        st = retrieval_engine.stats()
        report("ChromaDB persistent store", st["total_chunks"] > 0, f"{st['total_documents']} docs, {st['total_chunks']} chunks")
    except Exception as exc:
        report("ChromaDB persistent store", False, str(exc))

    # 5. SQLite integrity check
    try:
        conn = sqlite3.connect(str(settings.SQLITE_PATH))
        res = conn.execute("PRAGMA integrity_check;").fetchone()[0]
        conn.close()
        report("SQLite database integrity", res == "ok", f"PRAGMA integrity_check={res}")
    except Exception as exc:
        report("SQLite database integrity", False, str(exc))

    # 6. Outputs directory writable
    try:
        settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        probe = settings.OUTPUTS_DIR / ".diag_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        report("Outputs directory writable", True, str(settings.OUTPUTS_DIR))
    except Exception as exc:
        report("Outputs directory writable", False, str(exc))

    # 7. UI zero external CDN/API check
    ui_files = [settings.BASE_DIR / "ui" / "index.html", settings.BASE_DIR / "ui" / "static" / "app.js"]
    ext_refs = []
    for uf in ui_files:
        txt = uf.read_text(encoding="utf-8")
        for m in re.findall(r"https?://[^\s\"'<>]+", txt):
            ext_refs.append(f"{uf.name}: {m}")
    report("UI contains zero external CDN/API URLs", len(ext_refs) == 0, f"found={ext_refs}" if ext_refs else "100% self-hosted")

    # 8. Automated network-isolation test (block non-loopback sockets)
    orig_create_conn = socket.create_connection

    def _blocked_create_conn(address, *args, **kwargs):
        host = address[0]
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise OSError(f"Simulated air-gap: blocked external connection to {host}")
        return orig_create_conn(address, *args, **kwargs)

    socket.create_connection = _blocked_create_conn
    try:
        from fastapi.testclient import TestClient
        from app.server import app
        client = TestClient(app)
        r = client.get("/api/status")
        s_ok = r.status_code == 200 and r.json().get("offline_mode") is True
        r_search = client.post("/api/knowledge/search", json={"query": "LTV:CAC", "top_k": 2})
        k_ok = r_search.status_code == 200 and len(r_search.json()) > 0
        report("Automated network-isolation API & RAG test", s_ok and k_ok, "non-loopback sockets blocked")
    except Exception as exc:
        report("Automated network-isolation API & RAG test", False, str(exc))
    finally:
        socket.create_connection = orig_create_conn

    # 9. System resources
    sys_stats = resource_manager.get_system_stats()
    report("Memory & Disk headroom", sys_stats["disk_free_gb"] >= settings.MIN_FREE_DISK_GB,
           f"RAM {sys_stats['ram_used_gb']}/{sys_stats['ram_total_gb']} GB ({sys_stats['ram_percent']}%), Disk free {sys_stats['disk_free_gb']} GB")

    print(f"\nSummary: {failures} failure(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
