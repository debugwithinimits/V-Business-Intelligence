"""Explicit-Consent Presentation Memory & Custom Design Presets."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings


def _memory_path() -> Path:
    settings.DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    return settings.DATABASE_DIR / "presentation_memory.json"


def _load_memory() -> Dict[str, Any]:
    p = _memory_path()
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"presets": {}, "preferences": {}}


def _save_memory(data: Dict[str, Any]) -> None:
    _memory_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def save_design_preset(name: str, design: Dict[str, Any]) -> Dict[str, Any]:
    """Persist a named design preset ONLY when explicitly requested by the user."""
    clean = (name or "").strip()
    if not clean:
        raise ValueError("Preset name is required.")
    mem = _load_memory()
    mem["presets"][clean] = {
        "name": clean,
        "design": design,
        "saved_at": datetime.now().isoformat(),
    }
    _save_memory(mem)
    return mem["presets"][clean]


def list_design_presets() -> List[Dict[str, Any]]:
    return list(_load_memory().get("presets", {}).values())


def get_design_preset(name: str) -> Optional[Dict[str, Any]]:
    return _load_memory().get("presets", {}).get(name)
