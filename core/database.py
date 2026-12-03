import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from core.config import settings


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """SQLite persistence layer for V Business Intelligence."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or settings.SQLITE_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    filepath TEXT NOT NULL,
                    file_hash TEXT NOT NULL UNIQUE,
                    file_type TEXT NOT NULL,
                    category TEXT DEFAULT 'general',
                    page_count INTEGER DEFAULT 1,
                    chunk_count INTEGER DEFAULT 0,
                    ocr_used INTEGER DEFAULT 0,
                    indexed_at TEXT NOT NULL,
                    status TEXT DEFAULT 'indexed'
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    model TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS research_reports (
                    id TEXT PRIMARY KEY,
                    question TEXT NOT NULL,
                    sub_questions_json TEXT NOT NULL,
                    report_markdown TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    output_path TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS startup_projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    module_type TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    result_markdown TEXT NOT NULL,
                    output_path TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS nec_sessions (
                    id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL,
                    case_id TEXT,
                    case_title TEXT NOT NULL,
                    duration_minutes INTEGER DEFAULT 30,
                    solution_json TEXT NOT NULL,
                    output_files_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS nec_workflows (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    prompt_text TEXT NOT NULL,
                    current_stage INTEGER DEFAULT 1,
                    stages_json TEXT NOT NULL,
                    approved_stages_json TEXT DEFAULT '[]',
                    finance_inputs_json TEXT DEFAULT '{}',
                    slides_json TEXT DEFAULT '[]',
                    updated_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS training_runs (
                    id TEXT PRIMARY KEY,
                    base_model TEXT NOT NULL,
                    dataset_path TEXT NOT NULL,
                    adapter_dir TEXT NOT NULL,
                    status TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    metrics_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS generated_files (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    module TEXT NOT NULL,
                    filepath TEXT NOT NULL,
                    size_bytes INTEGER DEFAULT 0,
                    validated INTEGER DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    # --- Settings ---
    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
            if row is None:
                return default
            try:
                return json.loads(row["value"])
            except json.JSONDecodeError:
                return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        serialized = json.dumps(value) if not isinstance(value, str) else value
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, serialized, _utc_now()),
            )

    # --- Documents ---
    def get_document_by_hash(self, file_hash: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE file_hash = ?", (file_hash,)).fetchone()
            return dict(row) if row else None

    def upsert_document(self, doc: Dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (id, filename, filepath, file_hash, file_type, category, page_count, chunk_count, ocr_used, indexed_at, status)
                VALUES (:id, :filename, :filepath, :file_hash, :file_type, :category, :page_count, :chunk_count, :ocr_used, :indexed_at, :status)
                ON CONFLICT(id) DO UPDATE SET
                    filename=excluded.filename,
                    filepath=excluded.filepath,
                    chunk_count=excluded.chunk_count,
                    status=excluded.status,
                    indexed_at=excluded.indexed_at
                """,
                doc,
            )

    def list_documents(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM documents ORDER BY indexed_at DESC").fetchall()
            return [dict(r) for r in rows]

    def delete_document(self, doc_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    # --- Generated Files ---
    def register_generated_file(
        self, file_id: str, title: str, file_type: str, module: str, filepath: str, size_bytes: int, validated: bool = True
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO generated_files (id, title, file_type, module, filepath, size_bytes, validated, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (file_id, title, file_type, module, filepath, size_bytes, 1 if validated else 0, _utc_now()),
            )

    def list_generated_files(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM generated_files ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    # --- Conversations ---
    def save_message(self, conversation_id: str, title: str, model: str, role: str, content: str, citations: list | None = None) -> None:
        now = _utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations (id, title, model, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at, model=excluded.model
                """,
                (conversation_id, title[:80], model, now, now),
            )
            conn.execute(
                """
                INSERT INTO messages (conversation_id, role, content, citations_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (conversation_id, role, content, json.dumps(citations or []), now),
            )

    def list_conversations(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM conversations ORDER BY updated_at DESC LIMIT 30").fetchall()
            return [dict(r) for r in rows]

    def get_messages(self, conversation_id: str) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC", (conversation_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    # --- Research, NEC, Training ---
    def save_research_report(self, report_id: str, question: str, sub_questions: list, report_md: str, citations: list, output_path: str | None) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO research_reports (id, question, sub_questions_json, report_markdown, citations_json, output_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (report_id, question, json.dumps(sub_questions), report_md, json.dumps(citations), output_path, _utc_now()),
            )

    def list_research_reports(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM research_reports ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def save_nec_session(self, session_id: str, mode: str, case_id: str | None, case_title: str, duration_minutes: int, solution: dict, output_files: list) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO nec_sessions (id, mode, case_id, case_title, duration_minutes, solution_json, output_files_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, mode, case_id, case_title, duration_minutes, json.dumps(solution), json.dumps(output_files), _utc_now()),
            )

    def list_nec_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM nec_sessions ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def save_training_run(self, run_id: str, base_model: str, dataset_path: str, adapter_dir: str, status: str, config: dict, metrics: dict) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO training_runs (id, base_model, dataset_path, adapter_dir, status, config_json, metrics_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET status=excluded.status, metrics_json=excluded.metrics_json
                """,
                (run_id, base_model, dataset_path, adapter_dir, status, json.dumps(config), json.dumps(metrics), _utc_now()),
            )

    def list_training_runs(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM training_runs ORDER BY created_at DESC LIMIT 20").fetchall()
            return [dict(r) for r in rows]


db = Database()
