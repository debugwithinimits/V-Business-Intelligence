"""Run 3 unfamiliar NEC-style challenges through the full 4-stage workflow and save to outputs/demo_nec_showcase/."""
import json
import shutil
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.config import settings
from inference.ollama_client import ollama_client
from nec.workflow import create_workflow, export_workflow_deliverables, run_stage, update_and_approve_stage

CHALLENGES = [
    {
        "slug": "01_circular_ewaste_campus",
        "title": "Campus Circular E-Waste & Refurbished Laptop Hub",
        "mode": "case_solver",
        "model": "qwen3:8b",
        "prompt": (
            "University students and IT parks discard functional 3-year-old laptops while first-year engineering "
            "students struggle to afford reliable machines. Design a sustainable campus-linked refurbishment "
            "and leasing venture with INR 3 Lakh seed capital."
        ),
        "finance": {
            "business_name": "ReCompute Campus",
            "currency": "INR",
            "months": 12,
            "initial_cash": 300000.0,
            "starting_customers": 20,
            "monthly_new_customers": 15,
            "monthly_churn_rate": 0.03,
            "price_per_unit": 1200.0,
            "variable_cost_per_unit": 350.0,
            "fixed_monthly_opex": 45000.0,
            "monthly_marketing_spend": 12000.0,
            "tax_rate": 0.25,
        },
    },
    {
        "slug": "02_tier2_water_iot",
        "title": "Smart Borewell & Tanker Water Quality SaaS for Hostels",
        "mode": "rapid_ideation",
        "model": "qwen3:4b",
        "prompt": (
            "Private hostels and PGs in Tier-2 college towns rely on irregular water tankers and borewells with "
            "high TDS/contamination risk. Design a B2B IoT + SaaS monitoring and automated RO-maintenance service."
        ),
        "finance": {
            "business_name": "AquaGuard Hostels",
            "currency": "INR",
            "months": 12,
            "initial_cash": 400000.0,
            "starting_customers": 15,
            "monthly_new_customers": 10,
            "monthly_churn_rate": 0.02,
            "price_per_unit": 3500.0,
            "variable_cost_per_unit": 900.0,
            "fixed_monthly_opex": 60000.0,
            "monthly_marketing_spend": 18000.0,
            "tax_rate": 0.25,
        },
    },
    {
        "slug": "03_nec_national_ecell_sponsorship",
        "title": "Multi-City Inter-College E-Summit Sponsorship Consortium",
        "mode": "sponsorship_strategist",
        "model": "qwen3:4b",
        "prompt": (
            "Five engineering college E-Cells in Western India want to pool their flagship E-Summits into a "
            "single regional sponsorship consortium reaching 12,000 students to attract national FinTech and SaaS sponsors."
        ),
        "finance": {
            "business_name": "WestZone E-Summit Consortium",
            "currency": "INR",
            "months": 12,
            "initial_cash": 150000.0,
            "starting_customers": 5,
            "monthly_new_customers": 2,
            "monthly_churn_rate": 0.05,
            "price_per_unit": 75000.0,
            "variable_cost_per_unit": 20000.0,
            "fixed_monthly_opex": 50000.0,
            "monthly_marketing_spend": 15000.0,
            "tax_rate": 0.25,
        },
    },
]


def main() -> None:
    demo_dir = settings.OUTPUTS_DIR / "demo_nec_showcase"
    demo_dir.mkdir(parents=True, exist_ok=True)

    for ch in CHALLENGES:
        print(f"\n=== Running {ch['slug']} ({ch['model']}) ===")
        wf = create_workflow(ch["title"], ch["mode"], ch["prompt"], ch["finance"])
        wf_id = wf["id"]

        for stage in (1, 2, 3, 4):
            wf = run_stage(wf_id, stage, model=ch["model"])
            payload = {"slides": wf["slides"]} if stage == 4 else wf["stages"][str(stage)]
            wf = update_and_approve_stage(wf_id, stage, payload, approve=True)
            print(f"  Stage {stage} completed & approved.")

        exp = export_workflow_deliverables(wf_id)
        slug_dir = demo_dir / ch["slug"]
        slug_dir.mkdir(parents=True, exist_ok=True)

        for src in (exp["pptx"]["filepath"], exp["xlsx_path"], exp["pdf"]["filepath"]):
            shutil.copy2(src, slug_dir / Path(src).name)

        (slug_dir / "workflow_summary.json").write_text(json.dumps(wf, indent=2), encoding="utf-8")
        print(f"  Exported to {slug_dir} (slides={exp['pptx']['slide_count']})")

    ollama_client.unload_all_models()
    print("\nAll 3 unfamiliar NEC challenges completed and exported!")


if __name__ == "__main__":
    main()
