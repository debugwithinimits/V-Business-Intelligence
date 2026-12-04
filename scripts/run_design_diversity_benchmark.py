"""Design Diversity & Visual Quality Benchmark across 11 Domains."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import settings
from presentations.ai_creator import select_design_identity
from presentations.asset_library import asset_catalog_stats
from presentations.color_intelligence import contrast_ratio
from presentations.design_systems import DESIGN_SYSTEMS
from presentations.layout_catalog import LAYOUT_CATALOG
from presentations.typography import discover_installed_fonts


BRIEFS = [
    {"title": "AI Edge Chip Seed Pitch", "category": "investor_pitch", "audience": "Venture Capital", "purpose": "Raise Seed", "depth": "executive", "slide_count": 10},
    {"title": "ReLoop Circular Tech Startup", "category": "investor_pitch", "audience": "Impact Investors", "purpose": "Raise Series A", "depth": "executive", "slide_count": 12},
    {"title": "Q4 SaaS Financial Performance", "category": "financial_analysis", "audience": "CFO & Board", "purpose": "Review P&L", "depth": "detailed_analytical", "slide_count": 8},
    {"title": "National E-Waste Consulting Strategy", "category": "business_strategy", "audience": "Executive Committee", "purpose": "Strategic Expansion", "depth": "executive", "slide_count": 9},
    {"title": "Semiconductor Fab Engineering Architecture", "category": "technology_overview", "audience": "Hardware Engineers", "purpose": "System Design", "depth": "technical", "slide_count": 9},
    {"title": "Transformer Attention Academic Lecture", "category": "academic_technical", "audience": "CS Students", "purpose": "Teach Core Concepts", "depth": "technical", "slide_count": 8},
    {"title": "CRISPR Off-Target Scientific Findings", "category": "scientific_research", "audience": "Research Peers", "purpose": "Present Evidence", "depth": "detailed_analytical", "slide_count": 8},
    {"title": "Classroom STEM Robotics Curriculum", "category": "academic_technical", "audience": "Undergraduate Students", "purpose": "Classroom Teaching", "depth": "executive", "slide_count": 7},
    {"title": "Spatial Headset Product Launch Keynote", "category": "business_strategy", "audience": "Press & Consumers", "purpose": "Apple-style Brand Launch", "depth": "executive", "slide_count": 6},
    {"title": "Enterprise Annual Governance Review", "category": "business_strategy", "audience": "Corporate Board", "purpose": "Annual Governance", "depth": "executive", "slide_count": 9},
]


def main() -> None:
    installed = set(discover_installed_fonts(250))
    rows = []
    for b in BRIEFS:
        d = select_design_identity(b)
        cr = contrast_ratio(d["text_hex"], d["bg_hex"])
        rows.append({
            "title": b["title"],
            "design_system": d["id"],
            "domain": d["domain"],
            "bg_hex": d["bg_hex"],
            "primary_hex": d["primary_hex"],
            "title_font": d["title_font"],
            "body_font": d["body_font"],
            "fonts_installed_locally": (d["title_font"] in installed and d["body_font"] in installed),
            "contrast_ratio": cr,
            "cover_style": d["cover_style"],
        })

    summary = {
        "total_design_systems": len(DESIGN_SYSTEMS),
        "total_layout_compositions": len(LAYOUT_CATALOG),
        "local_assets": asset_catalog_stats(),
        "installed_mac_fonts": len(installed),
        "tested_briefs": len(rows),
        "unique_design_systems_selected": len({r["design_system"] for r in rows}),
        "unique_fonts_used": len({r["title_font"] for r in rows}),
        "min_contrast": min(r["contrast_ratio"] for r in rows),
        "all_fonts_locally_installed": all(r["fonts_installed_locally"] for r in rows),
        "rows": rows,
    }
    out = settings.OUTPUTS_DIR / "benchmark_20" / "design_diversity_report.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
