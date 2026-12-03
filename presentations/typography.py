"""Offline macOS Font Discovery & Typography Intelligence."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List


FONT_DIRS = (
    Path("/System/Library/Fonts"),
    Path("/System/Library/Fonts/Supplemental"),
    Path("/Library/Fonts"),
    Path.home() / "Library" / "Fonts",
)

TYPOGRAPHY_PRESETS: Dict[str, Dict[str, Any]] = {
    "modern_minimal": {
        "name": "Modern Minimal",
        "title_font": "Helvetica Neue",
        "body_font": "Helvetica Neue",
        "caption_font": "Helvetica Neue",
        "numeric_font": "Menlo",
        "title_size": 34,
        "slide_title_size": 24,
        "body_size": 15,
        "caption_size": 11,
    },
    "executive_editorial": {
        "name": "Executive Editorial",
        "title_font": "Georgia",
        "body_font": "Helvetica Neue",
        "caption_font": "Helvetica Neue",
        "numeric_font": "Helvetica Neue",
        "title_size": 34,
        "slide_title_size": 24,
        "body_size": 15,
        "caption_size": 11,
    },
    "luxury_serif": {
        "name": "Luxury Serif & Clean Sans",
        "title_font": "Baskerville",
        "body_font": "Avenir Next",
        "caption_font": "Avenir Next",
        "numeric_font": "Avenir Next",
        "title_size": 36,
        "slide_title_size": 24,
        "body_size": 15,
        "caption_size": 11,
    },
    "tech_mono": {
        "name": "Futuristic Tech",
        "title_font": "Avenir Next",
        "body_font": "Arial",
        "caption_font": "Menlo",
        "numeric_font": "Menlo",
        "title_size": 34,
        "slide_title_size": 23,
        "body_size": 14,
        "caption_size": 11,
    },
    "academic_classic": {
        "name": "Academic Classic",
        "title_font": "Palatino",
        "body_font": "Calibri",
        "caption_font": "Calibri",
        "numeric_font": "Calibri",
        "title_size": 32,
        "slide_title_size": 22,
        "body_size": 15,
        "caption_size": 11,
    },
}

SAFE_FALLBACK_ORDER = ["Helvetica Neue", "Arial", "Georgia", "Verdana", "Calibri", "Times New Roman"]


def discover_installed_fonts(limit: int = 120) -> List[str]:
    """Scan local macOS font directories offline."""
    found: set[str] = set(SAFE_FALLBACK_ORDER)
    for d in FONT_DIRS:
        if not d.exists():
            continue
        for p in d.iterdir():
            if p.suffix.lower() in (".ttf", ".otf", ".ttc"):
                stem = p.stem.split("-")[0].split("_")[0].strip()
                if stem and not stem.startswith("."):
                    found.add(stem)
            if len(found) >= limit:
                break
    return sorted(found)


def resolve_safe_font(preferred: str, installed: List[str] | None = None) -> str:
    """Substitute missing fonts safely with an installed macOS font."""
    catalog = installed or discover_installed_fonts()
    low_map = {f.lower(): f for f in catalog}
    if (preferred or "").lower() in low_map:
        return low_map[preferred.lower()]
    for fb in SAFE_FALLBACK_ORDER:
        if fb.lower() in low_map:
            return low_map[fb.lower()]
    return "Helvetica Neue"


def recommend_typography(style_or_prompt: str) -> Dict[str, Any]:
    txt = (style_or_prompt or "").lower()
    installed = discover_installed_fonts()
    if any(k in txt for k in ("luxury", "gold", "serif", "baskerville", "premium")):
        preset = TYPOGRAPHY_PRESETS["luxury_serif"]
    elif any(k in txt for k in ("editorial", "mckinsey", "consulting", "georgia", "magazine")):
        preset = TYPOGRAPHY_PRESETS["executive_editorial"]
    elif any(k in txt for k in ("tech", "futuristic", "cyber", "ai", "quantum", "semiconductor")):
        preset = TYPOGRAPHY_PRESETS["tech_mono"]
    elif any(k in txt for k in ("academic", "scientific", "lecture", "research")):
        preset = TYPOGRAPHY_PRESETS["academic_classic"]
    else:
        preset = TYPOGRAPHY_PRESETS["modern_minimal"]

    return {
        **preset,
        "title_font": resolve_safe_font(preset["title_font"], installed),
        "body_font": resolve_safe_font(preset["body_font"], installed),
        "caption_font": resolve_safe_font(preset["caption_font"], installed),
        "numeric_font": resolve_safe_font(preset["numeric_font"], installed),
        "installed_count": len(installed),
    }


def list_typography_presets() -> List[Dict[str, Any]]:
    return [{"id": k, **v} for k, v in TYPOGRAPHY_PRESETS.items()]
