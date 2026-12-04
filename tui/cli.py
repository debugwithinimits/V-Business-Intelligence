"""Global `vbi` CLI dispatcher for macOS Terminal Edition."""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from core.config import settings


DEFAULT_DATA_DIR = Path.home() / "Library" / "Application Support" / "VBI"


def _data_dir() -> Path:
    raw = os.environ.get("VBI_DATA_DIR", "").strip()
    return Path(raw).expanduser().resolve() if raw else DEFAULT_DATA_DIR


def _repo_dir() -> Path:
    raw = os.environ.get("VBI_REPO_DIR", "").strip()
    return Path(raw).expanduser().resolve() if raw else settings.BASE_DIR


def _manifest_path() -> Path:
    return _data_dir() / "manifest.json"


# --- 1. Ollama Cold-Start Reliability ---
def wait_for_ollama_ready(
    base_url: str = "http://127.0.0.1:11434",
    timeout_s: float = 15.0,
    poll_interval_s: float = 0.5,
) -> Tuple[bool, str]:
    """Poll Ollama /api/tags with bounded timeout until responsive."""
    deadline = time.monotonic() + timeout_s
    last_err = "unreachable"
    while time.monotonic() <= deadline:
        try:
            resp = httpx.get(f"{base_url}/api/tags", timeout=2.0)
            if resp.status_code == 200:
                return True, "ready"
            last_err = f"http_{resp.status_code}"
        except Exception as exc:
            last_err = type(exc).__name__
        time.sleep(poll_interval_s)
    return False, f"startup_timeout ({last_err})"


def check_qwen_models(
    base_url: str = "http://127.0.0.1:11434",
    timeout_s: float = 15.0,
    retries: int = 3,
    delay_s: float = 1.0,
) -> Dict[str, Any]:
    """Distinguish Ollama startup delay/timeout from genuinely missing Qwen models."""
    ok, state = wait_for_ollama_ready(base_url=base_url, timeout_s=timeout_s)
    if not ok:
        return {"status": "startup_timeout", "detail": state, "models": [], "qwen_models": []}

    models: List[str] = []
    for attempt in range(max(1, retries)):
        try:
            resp = httpx.get(f"{base_url}/api/tags", timeout=3.0)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") or m.get("model") or "" for m in data.get("models", [])]
                models = [m for m in models if m]
                if models:
                    break
        except Exception:
            pass
        if attempt + 1 < retries:
            time.sleep(delay_s)

    qwen_models = [m for m in models if "qwen" in m.lower()]
    if qwen_models:
        return {"status": "ready_with_qwen", "detail": "ok", "models": models, "qwen_models": qwen_models}
    return {"status": "missing_qwen_model", "detail": "ollama_ready_no_qwen", "models": models, "qwen_models": []}


# --- 2. Safe, Idempotent User-Data Migration ---
def _sqlite_integrity_and_counts(db_path: Path) -> Tuple[bool, Dict[str, int]]:
    con = sqlite3.connect(db_path)
    try:
        integ = con.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        counts = {t: int(con.execute(f"SELECT COUNT(*) FROM \"{t}\"").fetchone()[0]) for t in tables}
        return (str(integ).lower() == "ok"), counts
    finally:
        con.close()


def _copy_tree_newer_only(src_dir: Path, dest_dir: Path) -> int:
    """Copy files from src_dir to dest_dir only when missing or newer in src; never overwrite newer dest."""
    if not src_dir.is_dir():
        return 0
    copied = 0
    for src_file in src_dir.rglob("*"):
        if not src_file.is_file():
            continue
        rel = src_file.relative_to(src_dir)
        dest_file = dest_dir / rel
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        if not dest_file.exists() or src_file.stat().st_mtime > dest_file.stat().st_mtime + 1e-6:
            shutil.copy2(src_file, dest_file)
            copied += 1
    return copied


def migrate_legacy_data(
    repo_dir: Optional[Path] = None,
    data_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Idempotently migrate repo-local data into data_dir with pre-migration backups & integrity checks."""
    src_root = (repo_dir or _repo_dir()).resolve()
    dst_root = (data_dir or _data_dir()).resolve()
    if src_root == dst_root:
        return {"skipped": True, "reason": "repo_and_data_dir_identical", "migrated_files": 0, "db_checks": {}}

    for sub in ("database", "outputs", "backups", "logs", "datasets", "knowledge_library"):
        (dst_root / sub).mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_dir = dst_root / "backups" / f"pre_migration_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    db_checks: Dict[str, Any] = {}
    for db_name in ("vbi.db", "nec_command_center.db"):
        src_db = src_root / "database" / db_name
        dst_db = dst_root / "database" / db_name
        if not src_db.is_file():
            continue

        # Back up existing destination DB and source DB before any action
        if dst_db.is_file():
            shutil.copy2(dst_db, backup_dir / f"dest_{db_name}")
        shutil.copy2(src_db, backup_dir / f"src_{db_name}")

        if dst_db.is_file() and dst_db.stat().st_mtime >= src_db.stat().st_mtime - 1e-6:
            ok, counts = _sqlite_integrity_and_counts(dst_db)
            db_checks[db_name] = {"action": "kept_newer_or_equal_dest", "integrity_ok": ok, "counts": counts}
            continue

        src_ok, src_counts = _sqlite_integrity_and_counts(src_db)
        if not src_ok:
            db_checks[db_name] = {"action": "skipped_corrupt_source", "integrity_ok": False, "counts": src_counts}
            continue

        tmp_db = dst_db.with_suffix(".db.tmp")
        shutil.copy2(src_db, tmp_db)
        dst_ok, dst_counts = _sqlite_integrity_and_counts(tmp_db)
        if not dst_ok:
            tmp_db.unlink(missing_ok=True)
            raise RuntimeError(f"Migrated DB integrity check failed for {db_name}; backup preserved at {backup_dir}")
        tmp_db.replace(dst_db)
        db_checks[db_name] = {
            "action": "migrated",
            "integrity_ok": dst_ok,
            "before_counts": src_counts,
            "after_counts": dst_counts,
        }

    migrated_files = 0
    for rel_tree in (
        "database/chroma",
        "knowledge_library",
        "outputs",
        "datasets",
        "presentations/user_templates",
    ):
        migrated_files += _copy_tree_newer_only(src_root / rel_tree, dst_root / rel_tree)

    return {
        "skipped": False,
        "backup_dir": str(backup_dir),
        "migrated_files": migrated_files,
        "db_checks": db_checks,
    }


def _backup_databases(prefix: str = "backup") -> Path | None:
    db_dir = _data_dir() / "database"
    if not db_dir.exists():
        return None
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = _data_dir() / "backups" / f"{prefix}_{ts}"
    dest.mkdir(parents=True, exist_ok=True)
    copied = 0
    for name in ("vbi.db", "nec_command_center.db"):
        src = db_dir / name
        if src.is_file():
            shutil.copy2(src, dest / name)
            copied += 1
    return dest if copied else None


def importlib_version(pkg: str) -> str:
    import importlib.metadata as m

    try:
        return m.version(pkg)
    except Exception:
        return "unknown"


def cmd_version() -> int:
    import textual

    repo = _repo_dir()
    git_rev = "unknown"
    try:
        git_rev = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        pass

    manifest = {}
    if _manifest_path().is_file():
        try:
            manifest = json.loads(_manifest_path().read_text(encoding="utf-8"))
        except Exception:
            pass

    print(f"VBI Terminal Edition v{settings.APP_VERSION} (git {git_rev})")
    print(f"macOS {platform.mac_ver()[0]} ({platform.machine()}) | Python {platform.python_version()}")
    print(f"Textual {textual.__version__} | Rich {importlib_version('rich')}")
    print(f"Repo: {repo}")
    print(f"Data Dir: {_data_dir()}")
    if manifest:
        print(f"Installed At: {manifest.get('installed_at', 'unknown')}")
    return 0


def cmd_doctor() -> int:
    from services.vbi_service import vbi_service

    print("=== VBI macOS Diagnostics (`vbi doctor`) ===")
    print(f"OS: macOS {platform.mac_ver()[0]} | Arch: {platform.machine()}")
    print(f"Terminal: {os.environ.get('TERM_PROGRAM', 'unknown')} | Shell: {os.environ.get('SHELL', 'unknown')}")
    print(f"Python: {sys.executable} ({platform.python_version()})")
    print(f"Repo Dir: {_repo_dir()}")
    print(f"Data Dir: {_data_dir()}")

    if platform.machine() != "arm64":
        print("[WARN] Non-Apple-Silicon CPU detected; mlx-lm fine-tuning requires Apple Silicon (arm64).")

    disk = shutil.disk_usage(str(_data_dir() if _data_dir().exists() else Path.home()))
    free_gb = round(disk.free / (1024 ** 3), 2)
    print(f"Disk Free: {free_gb} GB")

    st = vbi_service.get_system_status()
    res = st["resources"]
    print(f"RAM Available: {res.get('ram_available_gb', '?')} GB / {res.get('ram_total_gb', '?')} GB")
    print(f"Ollama Ready: {st['ollama_ok']} | Active Model: {st['active_model']} | Models: {st['available_models']}")
    if not st["ollama_ok"]:
        print(f"  Ollama Detail: {st.get('ollama_error', 'Not running')}")

    ppt = st["ppt_mcp"]
    print(f"PowerPoint Installed: {ppt.get('powerpoint_installed')} ({ppt.get('powerpoint_path', 'N/A')})")
    print(f"PowerPoint MCP Connected: {ppt.get('mcp_connected')} | Full Disk Access: {ppt.get('full_disk_access')}")
    if not ppt.get("mcp_connected") or not ppt.get("full_disk_access"):
        print("  Guidance: System Settings -> Privacy & Security -> Automation (allow terminal/VBI -> Microsoft PowerPoint)")
        print("            System Settings -> Privacy & Security -> Full Disk Access (enable for Terminal/iTerm2 if needed)")

    for db_name in ("vbi.db", "nec_command_center.db"):
        p = _data_dir() / "database" / db_name
        print(f"Database {db_name}: {'OK (' + str(p.stat().st_size) + ' bytes)' if p.is_file() else 'Not initialized yet (' + str(p) + ')'}")

    print(f"Launcher: {Path.home() / '.local' / 'bin' / 'vbi'}")
    print(f"Manifest: {'OK' if _manifest_path().is_file() else 'Missing'}")
    return 0


def cmd_setup(extra_args: list[str]) -> int:
    installer = _repo_dir() / "install.sh"
    if not installer.is_file():
        print(f"Installer not found at {installer}", file=sys.stderr)
        return 1
    return subprocess.call(["bash", str(installer), *extra_args])


def cmd_update(repo_override: Optional[Path] = None, data_override: Optional[Path] = None) -> int:
    repo = (repo_override or _repo_dir()).resolve()
    data_dir = (data_override or _data_dir()).resolve()

    # Refuse unsafe git pull if uncommitted tracked changes exist
    dirty = subprocess.check_output(
        ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"],
        text=True,
    ).strip()
    if dirty:
        print("ERROR: Uncommitted local changes detected in repository; refusing unsafe 'vbi update'.", file=sys.stderr)
        print("Recovery: Run 'git status', then commit or 'git stash' your changes before updating.", file=sys.stderr)
        return 1

    # Always back up databases before updating
    prev_env = os.environ.get("VBI_DATA_DIR")
    os.environ["VBI_DATA_DIR"] = str(data_dir)
    try:
        backup_dir = _backup_databases(prefix="pre_update")
    finally:
        if prev_env is None:
            os.environ.pop("VBI_DATA_DIR", None)
        else:
            os.environ["VBI_DATA_DIR"] = prev_env

    if backup_dir:
        print(f"Backed up databases to: {backup_dir}")

    print(f"Updating repository in {repo}...")
    rc = subprocess.call(["git", "-C", str(repo), "pull", "--ff-only"])
    if rc != 0:
        print("ERROR: 'git pull --ff-only' failed. Your local repo & databases were NOT overwritten.", file=sys.stderr)
        if backup_dir:
            print(f"Database backup preserved at: {backup_dir}", file=sys.stderr)
        return rc

    venv_py = repo / ".venv" / "bin" / "python"
    req = repo / "requirements.txt"
    if venv_py.is_file() and req.is_file():
        if shutil.which("uv"):
            dep_rc = subprocess.call(["uv", "pip", "install", "--python", str(venv_py), "-r", str(req)])
        else:
            dep_rc = subprocess.call([str(venv_py), "-m", "pip", "install", "-r", str(req)])
        if dep_rc != 0:
            print("ERROR: Dependency update failed.", file=sys.stderr)
            print("Recovery Path:", file=sys.stderr)
            print(f"  1. Re-run installer: bash {repo / 'install.sh'}", file=sys.stderr)
            if backup_dir:
                print(f"  2. Restore DBs if needed from: {backup_dir}", file=sys.stderr)
            return dep_rc

    return cmd_doctor()


def cmd_uninstall(assume_yes: bool = False) -> int:
    launcher = Path.home() / ".local" / "bin" / "vbi"
    data_dir = _data_dir()
    if not assume_yes:
        ans = input(
            f"Remove global launcher {launcher}? User data in {data_dir} will be PRESERVED. [y/N]: "
        ).strip().lower()
        if ans not in ("y", "yes"):
            print("Uninstall cancelled.")
            return 0

    if launcher.exists() or launcher.is_symlink():
        launcher.unlink()
        print(f"Removed {launcher}")
    else:
        print(f"Launcher {launcher} not present.")

    print(f"Preserved all user data, databases, presentations, models, and NEC records in:\n  {data_dir}")
    return 0


def cmd_web() -> int:
    import uvicorn
    from app.server import app

    print("Starting VBI Fallback Web Interface on http://127.0.0.1:8000 ...")
    uvicorn.run(app, host="127.0.0.1", port=8000)
    return 0


def cmd_tui() -> int:
    from tui.app import VBITerminalApp

    VBITerminalApp().run()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vbi", description="V-Business Intelligence Terminal Edition (macOS)")
    parser.add_argument(
        "command",
        nargs="?",
        default="tui",
        choices=["tui", "web", "doctor", "setup", "version", "update", "uninstall", "check-ollama", "migrate"],
    )
    parser.add_argument("--yes", "-y", action="store_true", help="Confirm non-interactively where supported")
    args, unknown = parser.parse_known_args(argv)

    if args.command == "tui":
        return cmd_tui()
    if args.command == "web":
        return cmd_web()
    if args.command == "doctor":
        return cmd_doctor()
    if args.command == "setup":
        return cmd_setup(unknown + (["--yes"] if args.yes else []))
    if args.command == "version":
        return cmd_version()
    if args.command == "update":
        return cmd_update()
    if args.command == "uninstall":
        return cmd_uninstall(assume_yes=args.yes)
    if args.command == "check-ollama":
        res = check_qwen_models()
        print(json.dumps(res))
        return 0
    if args.command == "migrate":
        res = migrate_legacy_data()
        print(json.dumps(res, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
