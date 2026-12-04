"""Local Offline Visual Asset Library (SVG Icons, Geometric Backgrounds, Diagrams & Charts)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


ASSET_LICENSE = "VBI-Local-Generated (100% Offline, Commercial & Educational Permitted)"

LOCAL_SVG_ICONS: Dict[str, str] = {
    "growth": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><path d="M8 52h48M14 44l14-14 10 8 16-20" fill="none" stroke="{color}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><path d="M44 18h10v10" fill="none" stroke="{color}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "circuit": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect x="18" y="18" width="28" height="28" rx="4" fill="none" stroke="{color}" stroke-width="4"/><path d="M32 6v12M32 46v12M6 32h12M46 32h12" stroke="{color}" stroke-width="4" stroke-linecap="round"/></svg>',
    "leaf": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><path d="M52 12C28 12 14 26 14 50c24 0 38-14 38-38z" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/><path d="M14 50L38 26" stroke="{color}" stroke-width="4" stroke-linecap="round"/></svg>',
    "shield": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><path d="M32 6l22 8v16c0 14-9 24-22 28C19 54 10 44 10 30V14l22-8z" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/></svg>',
    "target": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="24" fill="none" stroke="{color}" stroke-width="4"/><circle cx="32" cy="32" r="14" fill="none" stroke="{color}" stroke-width="4"/><circle cx="32" cy="32" r="4" fill="{color}"/></svg>',
    "layers": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><polygon points="32,8 56,20 32,32 8,20" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/><polyline points="8,32 32,44 56,32" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/><polyline points="8,44 32,56 56,44" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/></svg>',
    "globe": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="24" fill="none" stroke="{color}" stroke-width="4"/><ellipse cx="32" cy="32" rx="11" ry="24" fill="none" stroke="{color}" stroke-width="3"/><line x1="8" y1="32" x2="56" y2="32" stroke="{color}" stroke-width="3"/></svg>',
    "chart": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect x="10" y="34" width="10" height="20" fill="{color}"/><rect x="27" y="22" width="10" height="32" fill="{color}"/><rect x="44" y="10" width="10" height="44" fill="{color}"/></svg>',
}

CHART_STYLES_CATALOG: List[str] = [
    "column_growth", "bar_comparison", "line_trend", "pie_share",
    "doughnut_mix", "stacked_column", "waterfall_bridge", "kpi_spark",
]

DIAGRAM_TYPES_CATALOG: List[str] = [
    "four_stage_process", "pyramid_funnel", "timeline_roadmap",
    "two_column_comparison", "architecture_stack", "circular_flywheel",
]


def asset_catalog_stats() -> Dict[str, Any]:
    return {
        "svg_icons": len(LOCAL_SVG_ICONS),
        "chart_styles": len(CHART_STYLES_CATALOG),
        "diagram_types": len(DIAGRAM_TYPES_CATALOG),
        "license": ASSET_LICENSE,
    }


def save_local_svg_icon(out_dir: Path, icon_name: str, color_hex: str = "#10B981") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmpl = LOCAL_SVG_ICONS.get(icon_name, LOCAL_SVG_ICONS["growth"])
    svg_path = out_dir / f"icon_{icon_name}.svg"
    svg_path.write_text(tmpl.format(color=color_hex), encoding="utf-8")
    return svg_path


def generate_local_diagram_asset(
    run_dir: Path,
    slide_index: int,
    steps: List[Dict[str, str]],
    design: Dict[str, Any],
) -> Dict[str, Any]:
    """Render a crisp offline workflow/diagram PNG locally using matplotlib (zero remote assets)."""
    assets_dir = run_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    out_path = assets_dir / f"diagram_slide_{slide_index}.png"

    bg = design.get("bg_hex", "#0B0F19")
    prim = design.get("primary_hex", "#10B981")
    fg = design.get("text_hex", "#F8FAFC")
    surf = design.get("surface_hex", "#111827")

    fig, ax = plt.subplots(figsize=(9, 2.6), dpi=160)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)
    ax.axis("off")

    n = max(1, min(4, len(steps)))
    for i, st in enumerate(steps[:n]):
        x = i * (1.0 / n) + 0.02
        w = (1.0 / n) - 0.06
        rect = plt.Rectangle((x, 0.15), w, 0.70, facecolor=surf, edgecolor=prim, linewidth=2.0)
        ax.add_patch(rect)
        ax.text(x + w / 2, 0.65, f"{i+1}. {st.get('step', 'Stage')[:22]}", color=prim, fontsize=11, fontweight="bold", ha="center", va="center")
        ax.text(x + w / 2, 0.36, str(st.get("detail", ""))[:48], color=fg, fontsize=8.5, ha="center", va="center", wrap=True)
        if i < n - 1:
            ax.annotate("", xy=(x + w + 0.045, 0.50), xytext=(x + w + 0.005, 0.50), arrowprops=dict(arrowstyle="->", color=prim, lw=2))

    plt.tight_layout(pad=0.2)
    plt.savefig(out_path, facecolor=bg, dpi=160)
    plt.close(fig)

    return {
        "filepath": str(out_path),
        "license": ASSET_LICENSE,
        "attribution": "Generated locally by VBI Visual Asset Library",
        "kind": "diagram_png",
    }
