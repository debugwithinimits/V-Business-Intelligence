"""Run CampusCycle v4 through the Financial Reality Engine, Decision Matrix & Presentation Universe."""
import json
import shutil
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from agents.decision_matrix import campuscycle_five_strategies
from core.config import settings
from core.resource_manager import apply_offline_environment
from finance.engine import FinancialInputs, compute_financial_model
from finance.reality_checks import build_assumption_register, run_reality_checks
from finance.reality_engine import (
    RealityFinancialInputs,
    compute_reality_model,
    export_reality_workbook,
    run_four_scenarios,
    run_sensitivity_analysis,
)
from presentations.coach import generate_coaching_package
from presentations.generator import create_docx, export_to_pdf
from presentations.matcher import assign_slide_layouts, recommend_theme
from presentations.quality_checker import audit_presentation
from presentations.slide_engine import render_handout_pdf, render_slide_previews, render_themed_pptx
from presentations.visual_inspector import inspect_pptx_visually

apply_offline_environment()

OUT_DIR = settings.OUTPUTS_DIR / "campuscycle_reality_v4"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Old v3 simplified model (for transparent comparison)
    v3_inp = FinancialInputs(
        business_name="CampusCycle E-Waste", currency="INR", months=36, initial_cash=500000.0,
        starting_customers=30, monthly_new_customers=22, monthly_churn_rate=0.035,
        price_per_unit=1400.0, variable_cost_per_unit=420.0, fixed_monthly_opex=65000.0,
        monthly_marketing_spend=18000.0, tax_rate=0.25,
    )
    v3_sum = compute_financial_model(v3_inp)["summary"]

    # 2. New v4 Financial Reality Engine
    v4_inp = RealityFinancialInputs()
    v4_model = compute_reality_model(v4_inp)
    v4_sum = v4_model["summary"]
    scenarios = run_four_scenarios(v4_inp)
    sensitivity = run_sensitivity_analysis(v4_inp)
    checks = run_reality_checks(v4_model)
    assumptions = build_assumption_register(v4_inp)
    decision = campuscycle_five_strategies()

    comparison = {
        "v3_simplified": {
            "total_revenue": v3_sum["total_revenue"],
            "total_net_profit": v3_sum["total_net_profit"],
            "ending_cash": v3_sum["ending_cash"],
            "gross_margin_pct": v3_sum["gross_margin_pct"],
            "ltv_cac_ratio": v3_sum["ltv_cac_ratio"],
            "payback_months": v3_sum["payback_months"],
        },
        "v4_financial_reality": {
            "total_revenue": v4_sum["total_revenue"],
            "total_gross_profit": v4_sum["total_gross_profit"],
            "total_ebitda": v4_sum["total_ebitda"],
            "total_operating_profit": v4_sum["total_operating_profit"],
            "total_net_profit": v4_sum["total_net_profit"],
            "total_free_cash_flow": v4_sum["total_free_cash_flow"],
            "ending_cash": v4_sum["ending_cash"],
            "min_cash_balance": v4_sum["min_cash_balance"],
            "min_cash_month": v4_sum["min_cash_month"],
            "gross_margin_pct": v4_sum["gross_margin_pct"],
            "ltv_cac_ratio": v4_sum["ltv_cac_ratio"],
            "payback_months": v4_sum["payback_months"],
        },
    }
    (OUT_DIR / "v3_vs_v4_comparison.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    (OUT_DIR / "assumption_register.json").write_text(json.dumps(assumptions, indent=2), encoding="utf-8")
    (OUT_DIR / "reality_checks_and_sensitivity.json").write_text(
        json.dumps({"reality_checks": checks, "scenarios": scenarios, "sensitivity": sensitivity, "decision_matrix": decision}, indent=2),
        encoding="utf-8",
    )

    # 3. Export Reality Excel Workbook
    xlsx_path = export_reality_workbook(v4_model, scenarios, sensitivity, filename="campuscycle_v4_reality_financials")
    shutil.copy2(xlsx_path, OUT_DIR / xlsx_path.name)

    # 4. Build 14-Slide Competition Deck (1 Cover + 13 Content Slides)
    theme_id = recommend_theme(
        purpose="NEC & Seed Investor Financial Defence",
        audience="VC Partners & Competition Judges",
        industry="Sustainability, ESG and social impact",
        formality="modern",
        duration_minutes=12,
    )["recommended_theme"]["id"]

    raw_slides = [
        {
            "title": "Executive Summary — CampusCycle Reality Case",
            "bullets": [
                decision["winner"]["summary"],
                f"36-Mo Revenue: INR {v4_sum['total_revenue']:,.0f} | Free Cash Flow: INR {v4_sum['total_free_cash_flow']:,.0f} (Verified Engine)",
            ],
            "kpis": [
                {"label": "3-Yr Revenue", "value": f"INR {v4_sum['total_revenue']/1e5:,.1f}L"},
                {"label": "Gross Margin", "value": f"{v4_sum['gross_margin_pct']}%"},
                {"label": "LTV : CAC", "value": f"{v4_sum['ltv_cac_ratio']}x"},
                {"label": "Min Cash (M" + str(v4_sum['min_cash_month']) + ")", "value": f"INR {v4_sum['min_cash_balance']/1e5:,.1f}L"},
            ],
            "notes": "Lead with realistic, stress-tested unit economics rather than inflated projections.",
        },
        {
            "title": "Problem & Verified Campus Context",
            "bullets": [
                "Indian campuses discard functional electronics without certified data wiping (Working Assumption)",
                "Informal scrap captures minimal value and risks toxic disposal [01_entrepreneurship_and_startups.md, p.1]",
            ],
            "notes": "Separate observed campus pain from macro assumptions.",
        },
        {
            "title": "5-Strategy Business Decision Matrix",
            "table": [["Strategy", "Profit", "Scale", "Risk", "Weighted"]] + [
                [s["name"][:34], s["scores"]["profitability"], s["scores"]["scalability"], s["scores"]["risk"], s["weighted_score"]]
                for s in decision["ranked_strategies"]
            ],
            "notes": decision["why_winner_wins"],
        },
        {
            "title": "Winning Model & Failure Modes",
            "bullets": [decision["why_winner_wins"]] + [f"Failure Mode: {fm}" for fm in decision["what_could_make_it_fail"][:3]],
            "notes": "Show judges we explicitly understand what breaks the winning model.",
        },
        {
            "title": "Academic Seasonality & Lead Funnel",
            "bullets": [
                f"Funnel: {v4_inp.monthly_leads} leads -> {v4_inp.qualified_lead_rate*100:.0f}% qual -> {v4_inp.conversion_rate*100:.0f}% close = {v4_sum['base_monthly_new_customers']} new/mo (Working Assumption)",
                "May/June move-out peaks (1.35x) & July summer dip (0.70x) drive collection & working capital (Working Assumption)",
            ],
            "notes": "Explain why semester seasonality drives inventory and cash timing.",
        },
        {
            "title": "Full Direct Cost & CapEx Architecture",
            "bullets": [
                f"Logistics INR {v4_inp.collection_logistics_per_device}/dev + Storage INR {v4_inp.storage_per_device_mo} + Labor INR {v4_inp.refurb_labor_per_device} + Parts INR {v4_inp.spare_parts_per_device} (Working Assumption)",
                f"Campus Rev Share {v4_inp.campus_rev_share_pct*100:.0f}% + Initial CapEx INR {v4_inp.initial_capex:,.0f} + 18-mo Replacement CapEx (Source-backed estimate)",
            ],
            "notes": "Demonstrate every hidden physical cost is accounted for.",
        },
        {
            "title": "Unit Economics & Reality Checks",
            "bullets": [
                f"CAC: INR {v4_sum['cac']:,.0f} | LTV: INR {v4_sum['ltv']:,.0f} | LTV:CAC = {v4_sum['ltv_cac_ratio']}x | Payback: {v4_sum['payback_months']} mo (Verified Engine)",
                f"Break-Even: {v4_sum['breakeven_units_monthly']} units/mo | Reality Check Warnings: {checks['warning_count']} (Verified Engine)",
            ],
            "notes": "Contrast realistic v4 LTV:CAC vs naive v3 34.2x.",
        },
        {
            "title": "4-Scenario Comparison (36-Month)",
            "table": [["Scenario", "Revenue (INR)", "EBITDA (INR)", "Net Profit (INR)", "Min Cash (INR)"]] + [
                [k, f"{v['total_revenue']:,.0f}", f"{v['total_ebitda']:,.0f}", f"{v['total_net_profit']:,.0f}", f"{v['min_cash_balance']:,.0f}"]
                for k, v in scenarios.items()
            ],
            "notes": "Highlight survival even under Conservative and Severe Downside stress.",
        },
        {
            "title": "Scenario Revenue & Cash Flow",
            "bullets": [
                f"Base 36-Mo Operating Profit (EBIT): INR {v4_sum['total_operating_profit']:,.0f} | Taxes: INR {v4_sum['total_taxes']:,.0f} (Verified Engine)",
                f"Ending Cash: INR {v4_sum['ending_cash']:,.0f} after CapEx & Working Capital (Verified Engine)",
            ],
            "chart": {
                "title": "4-Scenario Ending Cash (INR Lakhs)",
                "unit": "INR Lakhs",
                "labels": list(scenarios.keys()),
                "values": [round(v["ending_cash"] / 1e5, 1) for v in scenarios.values()],
            },
            "notes": "Distinguish accounting net profit from actual free cash flow.",
        },
        {
            "title": "Sensitivity Analysis — Top 3 Drivers",
            "bullets": [f"Top Profit Drivers: {', '.join(sensitivity['top_3_profit_drivers'])} (Verified Engine)"] + [
                f"{d['label']}: Profit Swing INR {d['profit_swing']:,.0f}" for d in sensitivity["drivers"][:3]
            ],
            "chart": {
                "title": "Top 4 Profit Sensitivity Swings (INR Lakhs)",
                "unit": "INR Lakhs",
                "labels": [d["label"].split()[0] for d in sensitivity["drivers"][:4]],
                "values": [round(d["profit_swing"] / 1e5, 1) for d in sensitivity["drivers"][:4]],
            },
            "notes": "Focus management attention on the 3 highest-leverage variables.",
        },
        {
            "title": "Assumption Register & Evidence Tiers",
            "table": [["Parameter", "Value", "Evidence Tier", "Validation Action"]] + [
                [a["parameter"], str(a["value"]), a["classification"], a["validation_needed"][:42]]
                for a in assumptions[:5]
            ],
            "notes": "Be transparent with judges about what is verified vs requires pilot validation.",
        },
        {
            "title": "Risks, Mitigation & Implementation",
            "bullets": [
                "Yield Risk (<40%) -> Grade 100-device pilot batch before scaling CapEx",
                "Lease Default -> College ID verification + INR 500 refundable deposit",
                "Q1-Q4 Roadmap -> 3-campus pilot -> SISFS/NIDHI-PRAYAS grant -> 25 campuses",
            ],
            "notes": "Tie each major risk directly to an executable mitigation.",
        },
        {
            "title": "Judge-Ready Financial Defence & Ask",
            "bullets": [
                f"Seed / Grant Need: INR {v4_inp.initial_cash:,.0f} covers INR {v4_inp.initial_capex:,.0f} CapEx + working capital trough (Verified Engine)",
                f"Minimum Cash stays positive at INR {v4_sum['min_cash_balance']:,.0f} (Month {v4_sum['min_cash_month']}) (Verified Engine)",
            ],
            "notes": "Close with confidence backed by cash-flow survival math.",
        },
    ]

    deck_spec = {
        "deck_id": "campuscycle_reality_v4",
        "title": "CampusCycle — Financial Reality & Decision Case",
        "subtitle": "Commercial Viability & Stress-Tested 36-Month Model",
        "theme_id": theme_id,
        "slides": assign_slide_layouts(raw_slides),
        "citations": ["01_entrepreneurship_and_startups.md (p.1)", "02_finance_and_unit_economics.md (p.1)", "06_indian_startup_ecosystem_and_funding.md (p.1)"],
    }

    pptx_res = render_themed_pptx(deck_spec, filename="campuscycle_v4_deck")
    pptx_path = Path(pptx_res["filepath"])
    pdf_res = export_to_pdf(pptx_path)
    handout_path = render_handout_pdf(pptx_path, deck_spec)
    previews = render_slide_previews(Path(pdf_res["filepath"]), deck_id="campuscycle_v4")
    docx_res = create_docx(
        title="CampusCycle v4 — Financial Reality & Business Report",
        sections=[{"heading": s["title"], "bullets": s.get("bullets", []), "body": s.get("notes", ""), "table": s.get("table")} for s in raw_slides],
        filename="campuscycle_v4_report",
    )

    vis_report = inspect_pptx_visually(pptx_path, deck_spec=deck_spec)
    audit_report = audit_presentation(str(pptx_path), deck_spec=deck_spec, expected_finance=v4_sum)
    coach = generate_coaching_package(deck_spec, duration_minutes=12, audience="VC Partners & NEC Judges", use_llm=False)

    for src in (pptx_path, Path(pdf_res["filepath"]), handout_path, Path(docx_res["filepath"])):
        shutil.copy2(src, OUT_DIR / src.name)
    prev_out = OUT_DIR / "previews"
    prev_out.mkdir(exist_ok=True)
    for p in previews:
        shutil.copy2(p, prev_out / Path(p).name)

    (OUT_DIR / "speaker_script_and_qa.md").write_text(
        f"# CampusCycle v4 Speaker Script (12 Min)\n\n{coach['full_script']}\n\n## Judge Q&A\n" +
        "\n".join(f"- **Q: {q['question']}**\n  A: {q['strong_answer']}" for q in coach["judge_qa"]),
        encoding="utf-8",
    )
    (OUT_DIR / "quality_and_visual_report.json").write_text(
        json.dumps({"six_dimensional_audit": audit_report, "visual_inspection": vis_report}, indent=2),
        encoding="utf-8",
    )

    print("CampusCycle v4 Complete!")
    print("Slides:", pptx_res["slide_count"], "| 6D Score:", audit_report["overall_score"], "| Visual Score:", vis_report["visual_score"])
    print("v3 vs v4:", json.dumps(comparison, indent=2))


if __name__ == "__main__":
    main()
