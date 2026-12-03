"""Visual Style Intelligence translating aesthetic directions into cohesive slide designs."""
from __future__ import annotations

from typing import Any, Dict, List

from presentations.color_intelligence import resolve_palette_from_description
from presentations.typography import recommend_typography


VISUAL_STYLES: Dict[str, Dict[str, Any]] = {
    "apple_minimal": {
        "name": "Apple-Inspired Minimalism",
        "palette_hint": "minimal light clean white",
        "typography_hint": "modern minimal",
        "cover_style": "centered_minimal",
        "header_style": "minimal",
        "visual_system": "Apple Keynotes Minimal",
    },
    "mckinsey_consulting": {
        "name": "McKinsey-Style Consulting",
        "palette_hint": "corporate navy",
        "typography_hint": "editorial mckinsey",
        "cover_style": "top_banner",
        "header_style": "underline",
        "visual_system": "Executive Strategy Grid",
    },
    "luxury_gold": {
        "name": "Luxury Black & Gold",
        "palette_hint": "luxury black gold",
        "typography_hint": "luxury serif",
        "cover_style": "left_bar",
        "header_style": "underline",
        "visual_system": "Luxury Obsidian & Gold",
    },
    "modern_corporate": {
        "name": "Modern Corporate",
        "palette_hint": "corporate blue slate",
        "typography_hint": "modern minimal",
        "cover_style": "split_hero",
        "header_style": "pill",
        "visual_system": "Modern Corporate Clean",
    },
    "futuristic_tech": {
        "name": "Futuristic Technology",
        "palette_hint": "futuristic dark cyan purple",
        "typography_hint": "futuristic tech",
        "cover_style": "split_hero",
        "header_style": "pill",
        "visual_system": "Cyber Telemetry Dark",
    },
    "editorial_magazine": {
        "name": "Editorial Magazine",
        "palette_hint": "editorial cream crimson",
        "typography_hint": "editorial magazine",
        "cover_style": "centered_minimal",
        "header_style": "minimal",
        "visual_system": "Editorial Print Grid",
    },
    "swiss_minimal": {
        "name": "Swiss Minimalism",
        "palette_hint": "editorial white red",
        "typography_hint": "modern minimal",
        "cover_style": "left_bar",
        "header_style": "minimal",
        "visual_system": "Swiss International Typographic",
    },
    "academic_scientific": {
        "name": "Academic & Scientific",
        "palette_hint": "academic slate amber",
        "typography_hint": "academic lecture",
        "cover_style": "top_banner",
        "header_style": "underline",
        "visual_system": "Scholarly Structured",
    },
    "cinematic_storytelling": {
        "name": "Cinematic Storytelling",
        "palette_hint": "cinematic dark orange",
        "typography_hint": "modern minimal",
        "cover_style": "split_hero",
        "header_style": "minimal",
        "visual_system": "Cinematic Widescreen",
    },
    "creative_startup": {
        "name": "Creative Startup Pitch",
        "palette_hint": "creative coral teal",
        "typography_hint": "modern minimal",
        "cover_style": "diagonal_band",
        "header_style": "pill",
        "visual_system": "High-Energy Venture Pitch",
    },
}


def resolve_visual_style(style_or_prompt: str) -> Dict[str, Any]:
    txt = (style_or_prompt or "").lower()
    matched_id = "modern_corporate"
    keywords = {
        "apple_minimal": ("apple", "ultra minimal", "keynote"),
        "mckinsey_consulting": ("mckinsey", "consulting", "bcg", "strategy", "financial"),
        "luxury_gold": ("luxury", "gold", "premium", "vip", "black and gold"),
        "futuristic_tech": ("futuristic", "cyber", "ai", "quantum", "semiconductor", "tech"),
        "editorial_magazine": ("editorial", "magazine", "journal", "nytimes"),
        "swiss_minimal": ("swiss", "bauhaus", "typographic"),
        "academic_scientific": ("academic", "scientific", "university", "lecture", "research"),
        "cinematic_storytelling": ("cinematic", "storytelling", "dramatic", "film"),
        "creative_startup": ("creative", "startup", "venture", "pitch", "d2c"),
    }
    for sid, kws in keywords.items():
        if sid in txt or any(k in txt for k in kws):
            matched_id = sid
            break

    spec = VISUAL_STYLES[matched_id]
    pal = resolve_palette_from_description(spec["palette_hint"])
    typo = recommend_typography(spec["typography_hint"])
    return {
        "style_id": matched_id,
        "style_name": spec["name"],
        "theme_id": matched_id,
        "theme_name": spec["name"],
        "visual_system": spec["visual_system"],
        "cover_style": spec["cover_style"],
        "header_style": spec["header_style"],
        **pal,
        **typo,
    }


def list_visual_styles() -> List[Dict[str, Any]]:
    return [{"id": k, **v} for k, v in VISUAL_STYLES.items()]
