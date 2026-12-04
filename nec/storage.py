"""Dedicated SQLite persistence for NEC Command Center (preserves vbi.db untouched)."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from core.config import settings


def _db_path() -> Path:
    settings.DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    return settings.DATABASE_DIR / "nec_command_center.db"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def nec_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_nec_db() -> None:
    with nec_conn() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS nec_members (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                primary_role TEXT NOT NULL,
                backup_role TEXT NOT NULL,
                skills_json TEXT NOT NULL,
                attempts_count INTEGER DEFAULT 0,
                avg_score REAL DEFAULT 0.0,
                is_backup INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nec_attempts (
                id TEXT PRIMARY KEY,
                module TEXT NOT NULL,
                scenario_title TEXT NOT NULL,
                team_member_ids_json TEXT NOT NULL,
                restriction_mode TEXT NOT NULL,
                duration_seconds INTEGER DEFAULT 1800,
                submission_text TEXT NOT NULL,
                scores_json TEXT NOT NULL,
                overall_score REAL NOT NULL,
                unsupported_assumptions_json TEXT NOT NULL,
                judge_feedback_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nec_vault_entries (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                provenance TEXT NOT NULL,
                source_label TEXT NOT NULL,
                content_preview TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nec_finals_runs (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                restriction_mode TEXT NOT NULL,
                team_size INTEGER NOT NULL,
                member_ids_json TEXT NOT NULL,
                rounds_json TEXT NOT NULL,
                final_report_json TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nec_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)


init_nec_db()


def get_state(key: str, default: Optional[str] = None) -> Optional[str]:
    with nec_conn() as c:
        row = c.execute("SELECT value FROM nec_state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(key: str, value: str) -> None:
    now = _now()
    with nec_conn() as c:
        c.execute(
            """
            INSERT INTO nec_state (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
            """,
            (key, value, now),
        )


def upsert_member(
    name: str,
    primary_role: str,
    backup_role: str,
    skills: Dict[str, int],
    is_backup: bool = False,
    member_id: Optional[str] = None,
) -> Dict[str, Any]:
    mid = member_id or f"mem_{uuid.uuid4().hex[:8]}"
    now = _now()
    with nec_conn() as c:
        c.execute(
            """
            INSERT INTO nec_members (id, name, primary_role, backup_role, skills_json, is_backup, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                primary_role=excluded.primary_role,
                backup_role=excluded.backup_role,
                skills_json=excluded.skills_json,
                is_backup=excluded.is_backup,
                updated_at=excluded.updated_at
            """,
            (mid, name, primary_role, backup_role, json.dumps(skills), 1 if is_backup else 0, now),
        )
    return get_member(mid)  # type: ignore[return-value]


def get_member(member_id: str) -> Optional[Dict[str, Any]]:
    with nec_conn() as c:
        row = c.execute("SELECT * FROM nec_members WHERE id=?", (member_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["skills"] = json.loads(d.pop("skills_json"))
        d["is_backup"] = bool(d["is_backup"])
        return d


def list_members() -> List[Dict[str, Any]]:
    with nec_conn() as c:
        rows = c.execute("SELECT * FROM nec_members ORDER BY is_backup ASC, name ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["skills"] = json.loads(d.pop("skills_json"))
            d["is_backup"] = bool(d["is_backup"])
            out.append(d)
        return out


def record_attempt(
    module: str,
    scenario_title: str,
    member_ids: List[str],
    restriction_mode: str,
    duration_seconds: int,
    submission_text: str,
    scores: Dict[str, float],
    overall_score: float,
    unsupported_assumptions: List[str],
    judge_feedback: Dict[str, Any],
) -> Dict[str, Any]:
    aid = f"att_{uuid.uuid4().hex[:8]}"
    now = _now()
    with nec_conn() as c:
        c.execute(
            """
            INSERT INTO nec_attempts (
                id, module, scenario_title, team_member_ids_json, restriction_mode,
                duration_seconds, submission_text, scores_json, overall_score,
                unsupported_assumptions_json, judge_feedback_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aid, module, scenario_title, json.dumps(member_ids), restriction_mode,
                duration_seconds, submission_text, json.dumps(scores), overall_score,
                json.dumps(unsupported_assumptions), json.dumps(judge_feedback), now,
            ),
        )
        for mid in member_ids:
            row = c.execute("SELECT attempts_count, avg_score FROM nec_members WHERE id=?", (mid,)).fetchone()
            if row:
                cnt = int(row["attempts_count"] or 0)
                prev = float(row["avg_score"] or 0.0)
                new_cnt = cnt + 1
                new_avg = round(((prev * cnt) + overall_score) / new_cnt, 2)
                c.execute(
                    "UPDATE nec_members SET attempts_count=?, avg_score=?, updated_at=? WHERE id=?",
                    (new_cnt, new_avg, now, mid),
                )
    return {"id": aid, "module": module, "scenario_title": scenario_title, "overall_score": overall_score, "scores": scores, "created_at": now}


def list_attempts(limit: int = 30) -> List[Dict[str, Any]]:
    with nec_conn() as c:
        rows = c.execute("SELECT * FROM nec_attempts ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["member_ids"] = json.loads(d.pop("team_member_ids_json"))
            d["scores"] = json.loads(d.pop("scores_json"))
            d["unsupported_assumptions"] = json.loads(d.pop("unsupported_assumptions_json"))
            d["judge_feedback"] = json.loads(d.pop("judge_feedback_json"))
            out.append(d)
        return out


def add_vault_entry(title: str, provenance: str, source_label: str, preview: str) -> Dict[str, Any]:
    vid = f"nv_{uuid.uuid4().hex[:8]}"
    now = _now()
    with nec_conn() as c:
        c.execute(
            "INSERT INTO nec_vault_entries (id, title, provenance, source_label, content_preview, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (vid, title, provenance, source_label, preview[:400], now),
        )
    return {"id": vid, "title": title, "provenance": provenance, "source_label": source_label, "created_at": now}


def list_vault_entries(provenance: Optional[str] = None) -> List[Dict[str, Any]]:
    with nec_conn() as c:
        if provenance:
            rows = c.execute("SELECT * FROM nec_vault_entries WHERE provenance=? ORDER BY created_at DESC", (provenance,)).fetchall()
        else:
            rows = c.execute("SELECT * FROM nec_vault_entries ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


def save_finals_run(
    title: str,
    restriction_mode: str,
    member_ids: List[str],
    rounds: List[Dict[str, Any]],
    final_report: Dict[str, Any],
    status: str = "completed",
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    fid = run_id or f"fin_{uuid.uuid4().hex[:8]}"
    now = _now()
    with nec_conn() as c:
        c.execute(
            """
            INSERT INTO nec_finals_runs (id, title, restriction_mode, team_size, member_ids_json, rounds_json, final_report_json, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET rounds_json=excluded.rounds_json, final_report_json=excluded.final_report_json, status=excluded.status
            """,
            (fid, title, restriction_mode, len(member_ids), json.dumps(member_ids), json.dumps(rounds), json.dumps(final_report), status, now),
        )
    return {"id": fid, "title": title, "restriction_mode": restriction_mode, "team_size": len(member_ids), "rounds": rounds, "final_report": final_report, "status": status, "created_at": now}


def list_finals_runs(limit: int = 15) -> List[Dict[str, Any]]:
    with nec_conn() as c:
        rows = c.execute("SELECT * FROM nec_finals_runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["member_ids"] = json.loads(d.pop("member_ids_json"))
            d["rounds"] = json.loads(d.pop("rounds_json"))
            d["final_report"] = json.loads(d.pop("final_report_json"))
            out.append(d)
        return out
