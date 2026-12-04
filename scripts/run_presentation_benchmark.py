"""Resumable 20-Deck Real PowerPoint Benchmark Lab for VBI Master PowerPoint Expert."""
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import settings
from presentations.ai_creator import (
    generate_slides_content,
    plan_outline,
    select_design_identity,
    understand_request,
    validate_and_repair_slides,
)
from presentations.color_intelligence import contrast_ratio
from presentations.ppt_mcp_client import generate_via_powerpoint_mcp


# 20 diverse benchmark briefs across Business, Finance, Strategy, Tech, AI, Science,
# Education, Research, Marketing, Product Launch, Investor Pitch & Corporate Communication.
BENCHMARK_CASES = [
    ("investor_pitch_ai", "qwen3:8b", "Create a 4-slide investor pitch deck for an AI edge-inference chip startup."),
    ("investor_pitch_climate", "qwen3:4b", "Create a 4-slide seed investor deck for an industrial carbon-capture startup."),
    ("finance_saas", "qwen3:4b", "Prepare a 4-slide financial analysis presentation with revenue and margin charts for a B2B SaaS firm."),
    ("finance_bank", "qwen3:4b", "Prepare a 4-slide quarterly CFO financial performance briefing with KPIs and cost bridge."),
    ("strategy_ewaste", "qwen3:4b", "Create a 4-slide business strategy presentation for scaling campus e-waste recycling nationally."),
    ("strategy_retail", "qwen3:4b", "Create a 4-slide omnichannel retail turnaround strategy presentation for executive leadership."),
    ("tech_semiconductor", "qwen3:4b", "Create a 4-slide technology presentation on India's semiconductor manufacturing ecosystem."),
    ("tech_cloud", "qwen3:4b", "Prepare a 4-slide technical architecture presentation on zero-trust cloud microservices."),
    ("ai_agents", "qwen3:4b", "Make a 4-slide presentation explaining multi-agent LLM orchestration for enterprise workflows."),
    ("ai_safety", "qwen3:4b", "Create a 4-slide presentation on offline privacy-preserving AI governance in healthcare."),
    ("science_quantum", "qwen3:4b", "Make a 4-slide scientific presentation explaining quantum error correction."),
    ("science_battery", "qwen3:4b", "Prepare a 4-slide scientific research presentation on solid-state lithium battery electrolytes."),
    ("education_ml", "qwen3:4b", "Create a 4-slide academic lecture introducing transformer attention mechanisms to engineering students."),
    ("education_econ", "qwen3:4b", "Make a 4-slide university seminar presentation on monetary policy transmission mechanisms."),
    ("research_bio", "qwen3:4b", "Prepare a 4-slide research findings deck on CRISPR-Cas9 off-target mitigation methods."),
    ("research_energy", "qwen3:4b", "Create a 4-slide research briefing on grid-scale green hydrogen storage economics."),
    ("marketing_gtm", "qwen3:4b", "Build a 4-slide B2B go-to-market launch plan and conversion funnel presentation."),
    ("marketing_brand", "qwen3:4b", "Create a 4-slide consumer brand repositioning and customer retention strategy deck."),
    ("product_launch", "qwen3:4b", "Create an Apple-style 4-slide product launch keynote for a spatial computing headset."),
    ("corporate_board", "qwen3:4b", "Prepare a 4-slide annual corporate board review covering growth, risks, and capital allocation."),
]


def evaluate_deck(brief: Dict[str, Any], design: Dict[str, Any], slides: List[Dict[str, Any]], qc: Dict[str, Any], mcp_res: Dict[str, Any]) -> Dict[str, Any]:
    vtypes = [s.get("visual_type") for s in slides]
    unique_layouts = len(set(vtypes))
    consec_repeats = sum(1 for i in range(1, len(vtypes)) if vtypes[i] == vtypes[i - 1])
    cr = contrast_ratio(design["text_hex"], design["bg_hex"])
    pptx_ok = Path(mcp_res["filepath"]).exists() and Path(mcp_res["filepath"]).stat().st_size > 1000
    pdf_ok = bool(mcp_res.get("pdf_filepath")) and Path(mcp_res["pdf_filepath"]).exists() and Path(mcp_res["pdf_filepath"]).stat().st_size > 1000
    mv = mcp_res.get("mcp_verification") or {}
    png_count = int(mv.get("rendered_png_count", 0))
    return {
        "slide_count": len(slides),
        "unique_layouts": unique_layouts,
        "consecutive_repeats": consec_repeats,
        "contrast_ratio": cr,
        "charts": qc["charts_count"],
        "tables": qc["tables_count"],
        "empty_slides": qc["empty_slides"],
        "pptx_bytes": Path(mcp_res["filepath"]).stat().st_size if pptx_ok else 0,
        "pdf_bytes": Path(mcp_res["pdf_filepath"]).stat().st_size if pdf_ok else 0,
        "rendered_png_count": png_count,
        "layout_issues_after": mv.get("layout_issues_after"),
        "passed": (pptx_ok and pdf_ok and qc["empty_slides"] == 0 and cr >= 4.5 and consec_repeats == 0 and unique_layouts >= 3),
    }


def _save_report(report_path: Path, results: List[Dict[str, Any]]) -> None:
    passed_n = sum(1 for r in results if r.get("passed"))
    summary = {
        "total_target": len(BENCHMARK_CASES),
        "completed": len(results),
        "passed": passed_n,
        "unique_themes": len({r["theme"] for r in results}),
        "avg_unique_layouts": round(sum(r["unique_layouts"] for r in results) / len(results), 2) if results else 0,
        "avg_contrast": round(sum(r["contrast_ratio"] for r in results) / len(results), 2) if results else 0,
        "results": results,
    }
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")


def main() -> None:
    out_dir = settings.OUTPUTS_DIR / "benchmark_20"
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "benchmark_report.json"

    existing: List[Dict[str, Any]] = []
    if report_path.exists():
        try:
            existing = json.loads(report_path.read_text(encoding="utf-8")).get("results", [])
        except Exception:
            existing = []
    done_ids = {r["id"] for r in existing if r.get("passed") and r.get("pptx_bytes", 0) > 1000}
    results = [r for r in existing if r["id"] in done_ids]

    settings.OLLAMA_TIMEOUT_SECONDS = 120.0
    for idx, (slug, model_name, prompt) in enumerate(BENCHMARK_CASES, start=1):
        if slug in done_ids:
            print(f"[{idx:02d}/20] {slug}: CACHED (already passed)", flush=True)
            continue

        settings.DEFAULT_MODEL = model_name
        case_dir = out_dir / f"{slug}_{uuid.uuid4().hex[:4]}"
        case_dir.mkdir(parents=True, exist_ok=True)

        brief, model_used = understand_request(prompt)
        design = select_design_identity(brief)
        outline = plan_outline(prompt, brief, [])
        slides = generate_slides_content(prompt, brief, outline, design, [])
        slides, qc = validate_and_repair_slides(prompt, brief, slides)

        deck_spec = {
            "prompt": prompt,
            "brief": brief,
            "title": brief["title"],
            "subtitle": brief["subtitle"],
            "theme_id": design["theme_id"],
            "design": design,
            "slides": slides,
        }
        mcp_res = generate_via_powerpoint_mcp(deck_spec, filename=str(case_dir / f"{slug}.pptx"))
        try:
            from presentations.ppt_mcp_client import ppt_mcp_manager
            ppt_mcp_manager.send_command({"action": "close_all"}, timeout=15.0)
        except Exception:
            pass
        ev = evaluate_deck(brief, design, slides, qc, mcp_res)
        row = {
            "id": slug,
            "title": brief["title"],
            "category": brief["category"],
            "theme": design["theme_id"],
            "font": design["title_font"],
            "model": model_used,
            "pptx_path": mcp_res["filepath"],
            "pdf_path": mcp_res.get("pdf_filepath"),
            **ev,
        }
        results.append(row)
        _save_report(report_path, results)
        print(
            f"[{idx:02d}/20] {slug} ({model_used}): passed={ev['passed']} layouts={ev['unique_layouts']} "
            f"contrast={ev['contrast_ratio']} pptx={ev['pptx_bytes']}B pngs={ev['rendered_png_count']}",
            flush=True,
        )

    print("BENCHMARK COMPLETE:", report_path, flush=True)


if __name__ == "__main__":
    main()
