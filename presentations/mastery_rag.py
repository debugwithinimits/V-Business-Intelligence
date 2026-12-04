"""Offline Retrieval Engine for the 20-Module Presentation Mastery Library."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


LIBRARY_DIR = Path(__file__).resolve().parent / "mastery_library"


def load_mastery_modules() -> List[Dict[str, Any]]:
    p = LIBRARY_DIR / "modules.json"
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8"))


def load_research_index() -> Dict[str, Any]:
    p = LIBRARY_DIR / "research_index.json"
    if not p.exists():
        return {"sources": []}
    return json.loads(p.read_text(encoding="utf-8"))


def retrieve_mastery_guidance(category: str, prompt: str = "", top_k: int = 4) -> str:
    """Retrieve the most relevant mastery rules for Qwen without overwhelming context."""
    modules = load_mastery_modules()
    txt = f"{category} {prompt}".lower()

    scored: List[tuple[int, Dict[str, Any]]] = []
    for m in modules:
        score = 0
        tags = [t.lower() for t in m.get("tags", [])]
        if category.lower() in tags:
            score += 5
        if "all" in tags:
            score += 1
        for kw in tags:
            if kw != "all" and kw in txt:
                score += 2
        if any(w in txt for w in m.get("title", "").lower().split()):
            score += 1
        scored.append((score, m))

    scored.sort(key=lambda x: x[0], reverse=True)
    selected = [m for _, m in scored[:top_k]]
    lines = ["LOCAL PRESENTATION MASTERY RULES:"]
    for m in selected:
        lines.append(f"- [{m['title']}] " + " ".join(m["rules"]))
    return "\n".join(lines)
