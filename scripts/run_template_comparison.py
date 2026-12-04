"""Template Comparison Benchmark: Original AI vs Microsoft Template Adapted vs Redesigned."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import settings
from presentations.ai_creator import select_design_identity
from presentations.color_intelligence import contrast_ratio
from presentations.style_intelligence import resolve_visual_style
from presentations.template_library import get_template


TOPICS = [
    ("Investor Pitch", "investor_pitch", "ms_business_1"),
    ("Financial Report", "financial_analysis", "ms_finance_1"),
    ("Academic", "academic_technical", "office_thmx_madison"),
    ("Technology", "technology_overview", "office_thmx_circuit"),
    ("Business Strategy", "business_strategy", "office_thmx_atlas"),
]


def main() -> None:
    rows = []
    for label, cat, tpl_id in TOPICS:
        brief = {"title": f"{label} Benchmark", "category": cat, "audience": "Stakeholders"}
        d_orig = select_design_identity(brief)
        d_adap = select_design_identity(brief, template_id=tpl_id)
        tpl = get_template(tpl_id)
        styled = resolve_visual_style(f"{cat} executive modern")
        d_rede = {**d_adap, **styled, "primary_hex": d_adap["primary_hex"]}

        rows.append({
            "topic": label,
            "template_id": tpl_id,
            "template_layouts": tpl["layouts_count"] if tpl else 0,
            "approach_a_original": {
                "theme": d_orig["theme_id"],
                "contrast": contrast_ratio(d_orig["text_hex"], d_orig["bg_hex"]),
                "font": d_orig["title_font"],
            },
            "approach_b_adapted": {
                "theme": d_adap["theme_id"],
                "contrast": contrast_ratio(d_adap["text_hex"], d_adap["bg_hex"]),
                "font": d_adap["title_font"],
            },
            "approach_c_redesigned": {
                "theme": d_rede["style_id"],
                "contrast": contrast_ratio(d_rede["text_hex"], d_rede["bg_hex"]),
                "font": d_rede["title_font"],
            },
        })

    out = settings.OUTPUTS_DIR / "benchmark_20" / "template_comparison.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
