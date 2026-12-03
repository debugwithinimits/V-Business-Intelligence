"""Local Visual Asset Library (offline charts, diagrams, textures & Presentation Universe)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


ASSET_LICENSE = "VBI-Local-Generated (Commercial & Offline Permitted)"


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
