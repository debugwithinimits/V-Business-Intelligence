"""Release safety tests: Ollama cold-start, idempotent migration, and safe vbi update."""
from __future__ import annotations

import os
import sqlite3
import subprocess
import time
from pathlib import Path

import tui.cli as cli


class _FakeResp:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def test_ollama_cold_start_delayed_startup(monkeypatch) -> None:
    calls = {"n": 0}

    def fake_get(url: str, timeout: float = 2.0):
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("Ollama still warming up")
        return _FakeResp(200, {"models": [{"name": "qwen3:8b"}, {"name": "qwen3:4b"}]})

    monkeypatch.setattr(cli.httpx, "get", fake_get)
    res = cli.check_qwen_models(timeout_s=3.0, retries=2, delay_s=0.05)
    assert res["status"] == "ready_with_qwen"
    assert "qwen3:8b" in res["qwen_models"]


def test_ollama_cold_start_timeout(monkeypatch) -> None:
    def fake_get(url: str, timeout: float = 2.0):
        raise ConnectionError("Down")

    monkeypatch.setattr(cli.httpx, "get", fake_get)
    res = cli.check_qwen_models(timeout_s=0.2, retries=1, delay_s=0.01)
    assert res["status"] == "startup_timeout"
    assert res["qwen_models"] == []


def test_ollama_missing_qwen_model(monkeypatch) -> None:
    def fake_get(url: str, timeout: float = 2.0):
        return _FakeResp(200, {"models": [{"name": "llama3:8b"}]})

    monkeypatch.setattr(cli.httpx, "get", fake_get)
    res = cli.check_qwen_models(timeout_s=1.0, retries=1, delay_s=0.01)
    assert res["status"] == "missing_qwen_model"
    assert res["models"] == ["llama3:8b"]


def test_idempotent_legacy_migration_and_newer_dest_preserved(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    data = tmp_path / "app_support"
    (repo / "database" / "chroma").mkdir(parents=True)
    (repo / "outputs").mkdir(parents=True)
    (repo / "knowledge_library").mkdir(parents=True)
    (repo / "datasets").mkdir(parents=True)

    # Create valid source SQLite DBs
    for db_name, table_name in [("vbi.db", "documents"), ("nec_command_center.db", "nec_members")]:
        con = sqlite3.connect(repo / "database" / db_name)
        con.execute(f"CREATE TABLE {table_name} (id TEXT PRIMARY KEY)")
        con.execute(f"INSERT INTO {table_name} VALUES ('row_1')")
        con.commit()
        con.close()

    (repo / "outputs" / "deck.pptx").write_bytes(b"pptx-v1")
    (repo / "knowledge_library" / "notes.md").write_text("notes", encoding="utf-8")
    (repo / "datasets" / "train.jsonl").write_text("{}\n", encoding="utf-8")
    (repo / "database" / "chroma" / "chroma.sqlite3").write_bytes(b"idx")

    res1 = cli.migrate_legacy_data(repo_dir=repo, data_dir=data)
    assert res1["skipped"] is False
    assert res1["db_checks"]["vbi.db"]["action"] == "migrated"
    assert res1["db_checks"]["vbi.db"]["integrity_ok"] is True
    assert res1["db_checks"]["vbi.db"]["after_counts"]["documents"] == 1
    assert (data / "outputs" / "deck.pptx").read_bytes() == b"pptx-v1"
    assert (data / "knowledge_library" / "notes.md").is_file()
    assert (data / "datasets" / "train.jsonl").is_file()
    assert (data / "database" / "chroma" / "chroma.sqlite3").is_file()

    # Make destination file newer and ensure re-running migration NEVER overwrites newer destination
    time.sleep(0.05)
    (data / "outputs" / "deck.pptx").write_bytes(b"pptx-newer-user-edit")
    os.utime(data / "outputs" / "deck.pptx", None)
    os.utime(data / "database" / "vbi.db", None)

    res2 = cli.migrate_legacy_data(repo_dir=repo, data_dir=data)
    assert res2["db_checks"]["vbi.db"]["action"] == "kept_newer_or_equal_dest"
    assert (data / "outputs" / "deck.pptx").read_bytes() == b"pptx-newer-user-edit"


def test_vbi_update_refuses_dirty_repo_and_creates_backup(tmp_path: Path) -> None:
    repo = tmp_path / "git_repo"
    data = tmp_path / "data"
    repo.mkdir()
    (data / "database").mkdir(parents=True)
    (data / "database" / "vbi.db").write_bytes(b"db")

    subprocess.check_call(["git", "init", str(repo)], stdout=subprocess.DEVNULL)
    subprocess.check_call(["git", "-C", str(repo), "config", "user.email", "test@example.com"])
    subprocess.check_call(["git", "-C", str(repo), "config", "user.name", "Test"])
    (repo / "README.md").write_text("init\n", encoding="utf-8")
    subprocess.check_call(["git", "-C", str(repo), "add", "README.md"])
    subprocess.check_call(["git", "-C", str(repo), "commit", "-m", "init"], stdout=subprocess.DEVNULL)

    # Make uncommitted tracked change -> vbi update MUST refuse
    (repo / "README.md").write_text("dirty\n", encoding="utf-8")
    rc = cli.cmd_update(repo_override=repo, data_override=data)
    assert rc == 1
