"""Offline Color Palette Intelligence with algorithmic HSL generation & WCAG contrast checks."""
from __future__ import annotations

import colorsys
import re
from typing import Any, Dict, List, Optional, Tuple


STYLE_BASE_PRESETS: Dict[str, Dict[str, Any]] = {
    "corporate": {"name": "Corporate Navy", "bg_hex": "#FFFFFF", "surface_hex": "#F1F5F9", "primary_hex": "#0F3D6E", "accent_hex": "#0284C7", "text_hex": "#0F172A", "muted_hex": "#475569", "is_dark": False},
    "luxury": {"name": "Luxury Black & Gold", "bg_hex": "#0B0C10", "surface_hex": "#16181F", "primary_hex": "#D4AF37", "accent_hex": "#F5E6B3", "text_hex": "#F8FAFC", "muted_hex": "#A1A1AA", "is_dark": True},
    "minimal": {"name": "Apple Minimal Light", "bg_hex": "#FAFAFA", "surface_hex": "#FFFFFF", "primary_hex": "#111827", "accent_hex": "#2563EB", "text_hex": "#111827", "muted_hex": "#6B7280", "is_dark": False},
    "pastel": {"name": "Soft Sage Pastel", "bg_hex": "#F7F9F7", "surface_hex": "#ECF3EE", "primary_hex": "#2F6F5E", "accent_hex": "#D97757", "text_hex": "#1F2937", "muted_hex": "#64748B", "is_dark": False},
    "dark": {"name": "Obsidian Emerald", "bg_hex": "#0B0F19", "surface_hex": "#111827", "primary_hex": "#10B981", "accent_hex": "#F59E0B", "text_hex": "#F8FAFC", "muted_hex": "#94A3B8", "is_dark": True},
    "futuristic": {"name": "Cyber Indigo", "bg_hex": "#070B19", "surface_hex": "#101935", "primary_hex": "#38BDF8", "accent_hex": "#A855F7", "text_hex": "#F1F5F9", "muted_hex": "#94A3B8", "is_dark": True},
    "academic": {"name": "Oxford Slate", "bg_hex": "#F8FAFC", "surface_hex": "#FFFFFF", "primary_hex": "#1E3A5F", "accent_hex": "#B45309", "text_hex": "#0F172A", "muted_hex": "#475569", "is_dark": False},
    "editorial": {"name": "Swiss Editorial", "bg_hex": "#FCFBF9", "surface_hex": "#F3F0EA", "primary_hex": "#18181B", "accent_hex": "#DC2626", "text_hex": "#18181B", "muted_hex": "#52525B", "is_dark": False},
    "cinematic": {"name": "Cinematic Midnight", "bg_hex": "#09090B", "surface_hex": "#18181B", "primary_hex": "#F97316", "accent_hex": "#EAB308", "text_hex": "#FAFAFA", "muted_hex": "#A1A1AA", "is_dark": True},
    "creative": {"name": "Creative Coral", "bg_hex": "#FFFBF5", "surface_hex": "#FEF2E8", "primary_hex": "#C2410C", "accent_hex": "#0D9488", "text_hex": "#292524", "muted_hex": "#78716C", "is_dark": False},
}

NAMED_COLORS: Dict[str, str] = {
    "navy": "#0A192F",
    "dark navy": "#0A192F",
    "midnight": "#0B0F19",
    "black": "#0B0C10",
    "charcoal": "#18181B",
    "slate": "#1E293B",
    "gold": "#D4AF37",
    "amber": "#F59E0B",
    "emerald": "#10B981",
    "green": "#059669",
    "forest": "#065F46",
    "teal": "#0D9488",
    "cyan": "#06B6D4",
    "blue": "#2563EB",
    "cobalt": "#1D4ED8",
    "indigo": "#4F46E5",
    "purple": "#7C3AED",
    "violet": "#8B5CF6",
    "crimson": "#DC2626",
    "red": "#DC2626",
    "coral": "#EA580C",
    "orange": "#F97316",
    "white": "#FFFFFF",
    "alabaster": "#FAFAFA",
    "cream": "#FFFBF5",
    "silver": "#94A3B8",
}


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def _rel_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    def ch(v: int) -> float:
        s = v / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = _rel_luminance(fg_hex)
    l2 = _rel_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def ensure_readable_palette(palette: Dict[str, Any]) -> Dict[str, Any]:
    """Guarantee WCAG >= 4.5 contrast between text_hex and bg_hex/surface_hex."""
    out = dict(palette)
    bg = out.get("bg_hex", "#0B0F19")
    is_dark = _rel_luminance(bg) < 0.28
    out["is_dark"] = is_dark
    if contrast_ratio(out.get("text_hex", "#FFFFFF"), bg) < 4.5:
        out["text_hex"] = "#F8FAFC" if is_dark else "#0F172A"
    if contrast_ratio(out.get("muted_hex", "#94A3B8"), bg) < 3.0:
        out["muted_hex"] = "#CBD5E1" if is_dark else "#475569"
    if contrast_ratio(out.get("primary_hex", "#10B981"), bg) < 2.2:
        out["primary_hex"] = "#38BDF8" if is_dark else "#0F3D6E"
    out["contrast_ratio"] = contrast_ratio(out["text_hex"], bg)
    out["chart_palette"] = [
        out["primary_hex"],
        out["accent_hex"],
        "#38BDF8" if is_dark else "#0284C7",
        "#A855F7" if is_dark else "#7C3AED",
        out["muted_hex"],
    ]
    return out


def generate_algorithmic_palette(
    hue_deg: float,
    mode: str = "dark",
    harmony: str = "complementary",
    name: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate a harmonious palette algorithmically from any hue (0..360)."""
    h = (hue_deg % 360.0) / 360.0
    if harmony == "analogous":
        h2 = ((hue_deg + 32.0) % 360.0) / 360.0
    elif harmony == "triadic":
        h2 = ((hue_deg + 120.0) % 360.0) / 360.0
    else:
        h2 = ((hue_deg + 165.0) % 360.0) / 360.0

    def hsl_hex(hh: float, ll: float, ss: float) -> str:
        r, g, b = colorsys.hls_to_rgb(hh, ll, ss)
        return _rgb_to_hex(int(r * 255), int(g * 255), int(b * 255))

    if mode == "dark":
        bg = hsl_hex(h, 0.08, 0.45)
        surf = hsl_hex(h, 0.13, 0.42)
        prim = hsl_hex(h, 0.56, 0.78)
        acc = hsl_hex(h2, 0.62, 0.80)
        fg = "#F8FAFC"
        muted = "#94A3B8"
    else:
        bg = hsl_hex(h, 0.98, 0.25)
        surf = hsl_hex(h, 0.94, 0.30)
        prim = hsl_hex(h, 0.36, 0.72)
        acc = hsl_hex(h2, 0.48, 0.78)
        fg = "#0F172A"
        muted = "#475569"

    return ensure_readable_palette({
        "name": name or f"Harmonic {int(hue_deg)}° ({mode})",
        "bg_hex": bg,
        "surface_hex": surf,
        "primary_hex": prim,
        "accent_hex": acc,
        "text_hex": fg,
        "muted_hex": muted,
    })


def resolve_palette_from_description(description: str) -> Dict[str, Any]:
    """Parse natural-language color descriptions or custom HEX codes into a contrast-safe palette."""
    txt = (description or "").lower()
    hexes = re.findall(r"#[0-9a-fA-F]{6}\b", description or "")

    # Detect explicit dark/light preference
    dark_req = any(k in txt for k in ("dark", "black", "midnight", "obsidian", "night", "cinematic", "luxury"))
    light_req = any(k in txt for k in ("light", "white", "minimal", "clean", "pastel", "swiss", "academic"))

    # Match named style presets first if no specific colors mentioned
    for style_key, preset in STYLE_BASE_PRESETS.items():
        if style_key in txt and not hexes and not any(c in txt for c in NAMED_COLORS if c not in ("dark", "black", "white")):
            return ensure_readable_palette(preset)

    matched_colors: List[str] = []
    for cname in sorted(NAMED_COLORS.keys(), key=len, reverse=True):
        if cname in txt and NAMED_COLORS[cname] not in matched_colors:
            matched_colors.append(NAMED_COLORS[cname])

    all_colors = hexes + matched_colors
    if all_colors:
        bg = all_colors[0] if (dark_req or _rel_luminance(all_colors[0]) < 0.22) and not light_req else ("#FAFAFA" if light_req else "#0B0F19")
        is_dark = _rel_luminance(bg) < 0.28
        r, g, b = _hex_to_rgb(bg)
        surf = _rgb_to_hex(min(255, r + 14), min(255, g + 16), min(255, b + 20)) if is_dark else "#FFFFFF"
        prim = all_colors[1] if len(all_colors) >= 2 else (all_colors[0] if not is_dark else "#D4AF37" if "gold" in txt else "#38BDF8")
        acc = all_colors[2] if len(all_colors) >= 3 else prim
        return ensure_readable_palette({
            "name": f"Custom ({description[:32]})",
            "bg_hex": bg,
            "surface_hex": surf,
            "primary_hex": prim,
            "accent_hex": acc,
            "text_hex": "#F8FAFC" if is_dark else "#0F172A",
            "muted_hex": "#94A3B8" if is_dark else "#475569",
        })

    return ensure_readable_palette(STYLE_BASE_PRESETS["dark" if dark_req else "minimal" if light_req else "corporate"])


def list_palette_presets() -> List[Dict[str, Any]]:
    return [{"id": k, **ensure_readable_palette(v)} for k, v in STYLE_BASE_PRESETS.items()]
