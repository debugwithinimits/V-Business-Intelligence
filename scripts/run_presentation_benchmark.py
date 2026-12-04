"""20-Deck Presentation Benchmark Lab for VBI Master PowerPoint Expert."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import settings
from presentations.ai_creator import (
    plan_outline,
    select_design_identity,
    understand_request,
    validate_and_repair_slides,
    generate_slides_content,
)
from presentations.color_intelligence import contrast_ratio


BENCHMARK_PROMPTS = [
    ("investor_pitch_ai", "Create a 6-slide investor pitch deck for an AI edge-inference chip startup."),
    ("investor_pitch_climate", "Create a 6-slide seed investor deck for an industrial carbon-capture startup."),
    ("finance_saas", "Prepare a 6-slide financial analysis presentation with revenue and margin charts for a B2B SaaS firm."),
    ("finance_bank", "Prepare a 6-slide quarterly CFO financial performance briefing with KPIs and cost bridge."),
    ("strategy_ewaste", "Create a 6-slide business strategy presentation for scaling campus e-waste recycling nationally."),
    ("strategy_retail", "Create a 6-slide omnichannel retail turnaround strategy presentation for executive leadership."),
    ("tech_semiconductor", "Create a 6-slide technology presentation on India's semiconductor manufacturing ecosystem."),
    ("tech_cloud", "Prepare a 6-slide technical architecture presentation on zero-trust cloud microservices."),
    ("ai_agents", "Make a 6-slide presentation explaining multi-agent LLM orchestration for enterprise workflows."),
    ("ai_safety", "Create a 6-slide presentation on offline privacy-preserving AI governance in healthcare."),
    ("science_quantum", "Make a 6-slide scientific presentation explaining quantum error correction."),
    ("science_battery", "Prepare a 6-slide scientific research presentation on solid-state lithium battery electrolytes."),
    ("education_ml", "Create a 6-slide academic lecture introducing transformer attention mechanisms to engineering students."),
    ("education_econ", "Make a 6-slide university seminar presentation on monetary policy transmission mechanisms."),
    ("research_bio", "Prepare a 6-slide research findings deck on CRISPR-Cas9 off-target mitigation methods."),
    ("research_energy", "Create a 6-slide research briefing on grid-scale green hydrogen storage economics."),
    ("marketing_gtm", "Build a 6-slide B2B go-to-market launch plan and conversion funnel presentation."),
    ("marketing_brand", "Create a 6-slide consumer brand repositioning and customer retention strategy deck."),
    ("product_launch", "Create an Apple-style 6-slide product launch keynote for a spatial computing headset."),
    ("corporate_board", "Prepare a 6-slide annual corporate board review covering growth, risks, and capital allocation."),
]


def evaluate_deck(brief, design, slides, qc) -> dict:
    vtypes = [s.get("visual_type") for s in slides]
    unique_layouts = len(set(vtypes))
    consec_repeats = sum(1 for i in range(1, len(vtypes)) if vtypes[i] == vtypes[i - 1])
    generic_titles = sum(1 for s in slides[1:] if len(s.get("title", "").split()) < 3)
    cr = contrast_ratio(design["text_hex"], design["bg_hex"])
    return {
        "slide_count": len(slides),
        "unique_layouts": unique_layouts,
        "consecutive_repeats": consec_repeats,
        "generic_titles": generic_titles,
        "contrast_ratio": cr,
        "charts": qc["charts_count"],
        "tables": qc["tables_count"],
        "empty_slides": qc["empty_slides"],
        "repairs_count": qc["repairs_count"],
        "passed": (qc["empty_slides"] == 0 and cr >= 4.5 and consec_repeats == 0 and unique_layouts >= 4),
    }


def main() -> None:
    settings.DEFAULT_MODEL = settings.FAST_MODEL  # Use local qwen3:4b for rapid 20-deck benchmark sweep
    settings.OLLAMA_TIMEOUT_SECONDS = 45.0
    out_dir = settings.OUTPUTS_DIR / "benchmark_20"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for slug, prompt in BENCHMARK_PROMPTS:
        brief, model = understand_request(prompt)
        design = select_design_identity(brief)
        outline = plan_outline(prompt, brief, [])
        slides = generate_slides_content(prompt, brief, outline, design, [])
        slides, qc = validate_and_repair_slides(prompt, brief, slides)
        ev = evaluate_deck(brief, design, slides, qc)
        row = {
            "id": slug,
            "title": brief["title"],
            "category": brief["category"],
            "theme": design["theme_id"],
            "style": design.get("style_id"),
            "font": design["title_font"],
            "model": model,
            **ev,
        }
        results.append(row)
        print(f"[{len(results):02d}/20] {slug}: passed={ev['passed']} layouts={ev['unique_layouts']} contrast={ev['contrast_ratio']} charts={ev['charts']} tables={ev['tables']}", flush=True)

    passed_n = sum(1 for r in results if r["passed"])
    summary = {
        "total": len(results),
        "passed": passed_n,
        "unique_themes": len({r["theme"] for r in results}),
        "avg_unique_layouts": round(sum(r["unique_layouts"] for r in results) / len(results), 2),
        "avg_contrast": round(sum(r["contrast_ratio"] for r in results) / len(results), 2),
        "results": results,
    }
    (out_dir / "benchmark_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
