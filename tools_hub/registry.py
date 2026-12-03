"""Tools, Skills & Repositories Hub for V Business Intelligence."""
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from retrieval.engine import retrieval_engine


SKILL_SEARCH_ROOTS = [
    Path.home() / ".gemini" / "config" / "skills",
    Path.home() / ".gemini" / "config" / "plugins",
    Path.home() / ".gemini" / "antigravity-cli" / "builtin" / "skills",
]

SAFE_CLI_TOOLS = [
    {"name": "rtk", "desc": "Rust Token Killer — CLI proxy minimizing LLM token usage"},
    {"name": "ollama", "desc": "Local LLM runtime (127.0.0.1:11434)"},
    {"name": "tesseract", "desc": "OCR engine for scanned PDFs"},
    {"name": "uv", "desc": "Fast Python package & venv manager"},
    {"name": "git", "desc": "Version control for attached repositories"},
    {"name": "soffice", "desc": "LibreOffice headless PPTX/DOCX to PDF converter"},
]


def list_installed_tools() -> List[Dict[str, Any]]:
    tools = []
    for t in SAFE_CLI_TOOLS:
        path = shutil.which(t["name"])
        tools.append({
            "name": t["name"],
            "description": t["desc"],
            "installed": bool(path),
            "path": path or "",
        })
    return tools


def discover_skills(limit: int = 80) -> List[Dict[str, str]]:
    """Scan local Antigravity skill directories for SKILL.md manifests."""
    skills: List[Dict[str, str]] = []
    seen = set()
    for root in SKILL_SEARCH_ROOTS:
        if not root.exists():
            continue
        for md in sorted(root.rglob("SKILL.md")):
            if len(skills) >= limit:
                break
            name = md.parent.name
            if name in seen:
                continue
            seen.add(name)
            desc = ""
            try:
                lines = md.read_text(encoding="utf-8", errors="replace").splitlines()
                for ln in lines[:20]:
                    if ln.lower().startswith("description:"):
                        desc = ln.split(":", 1)[1].strip().strip('"').strip("'")
                        break
                if not desc:
                    for ln in lines:
                        s = ln.strip()
                        if s and not s.startswith("#") and not s.startswith("---"):
                            desc = s[:140]
                            break
            except Exception:
                pass
            skills.append({"name": name, "path": str(md), "description": desc[:160]})
    return skills


def list_repos() -> List[Dict[str, Any]]:
    return db.get_setting("registered_repos", []) or []


def add_repo(name: str, path_or_url: str, index_into_vault: bool = False) -> Dict[str, Any]:
    repos = list_repos()
    p = Path(path_or_url).expanduser()
    entry = {
        "name": name.strip() or p.name,
        "location": str(p) if p.exists() else path_or_url.strip(),
        "is_local": p.exists(),
        "indexed": False,
    }
    if index_into_vault and p.exists():
        res = retrieval_engine.index_directory(p, default_category=f"repo_{entry['name']}")
        entry["indexed"] = True
        entry["index_stats"] = res
    repos = [r for r in repos if r["name"] != entry["name"]]
    repos.insert(0, entry)
    db.set_setting("registered_repos", repos)
    return entry


def run_rtk_command(subcommand: str, target_dir: Optional[str] = None) -> Dict[str, Any]:
    """Run a safe, read-only rtk-compressed status/summary command."""
    allowed_prefixes = ("git status", "git log", "git diff", "ls", "find", "gain")
    cmd_clean = subcommand.strip()
    if not any(cmd_clean == p or cmd_clean.startswith(p + " ") for p in allowed_prefixes):
        raise ValueError(f"Only safe read-only rtk commands allowed: {', '.join(allowed_prefixes)}")
    rtk_bin = shutil.which("rtk")
    if not rtk_bin:
        raise RuntimeError("rtk is not installed on PATH.")
    cwd = Path(target_dir).expanduser() if target_dir else settings.BASE_DIR
    if not cwd.exists():
        raise FileNotFoundError(f"Directory not found: {cwd}")
    proc = subprocess.run(
        [rtk_bin] + cmd_clean.split(),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=20,
    )
    return {
        "command": f"rtk {cmd_clean}",
        "returncode": proc.returncode,
        "output": (proc.stdout or proc.stderr)[-4000:],
    }
