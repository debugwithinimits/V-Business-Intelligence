"""Global `vbi` CLI dispatcher for macOS Terminal Edition."""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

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


def _backup_databases() -> Path | None:
    db_dir = _data_dir() / "database"
    if not db_dir.exists():
        return None
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = _data_dir() / "backups" / f"backup_{ts}"
    dest.mkdir(parents=True, exist_ok=True)
    copied = 0
    for name in ("vbi.db", "nec_command_center.db"):
        src = db_dir / name
        if src.is_file():
            shutil.copy2(src, dest / name)
            copied += 1
    return dest if copied else None


def cmd_version() -> int:
    import rich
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


def importlib_version(pkg: str) -> str:
    import importlib.metadata as m

    try:
        return m.version(pkg)
    except Exception:
        return "unknown"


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


def cmd_update() -> int:
    repo = _repo_dir()
    backup_dir = _backup_databases()
    if backup_dir:
        print(f"Backed up databases to: {backup_dir}")

    print(f"Updating repository in {repo}...")
    rc = subprocess.call(["git", "-C", str(repo), "pull", "--ff-only"])
    if rc != 0:
        print("git pull failed (resolve local changes first). Your data was preserved.", file=sys.stderr)
        return rc

    venv_py = repo / ".venv" / "bin" / "python"
    req = repo / "requirements.txt"
    if shutil.which("uv") and venv_py.is_file() and req.is_file():
        subprocess.call(["uv", "pip", "install", "--python", str(venv_py), "-r", str(req)])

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
        choices=["tui", "web", "doctor", "setup", "version", "update", "uninstall"],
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
