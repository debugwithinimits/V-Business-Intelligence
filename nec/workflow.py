import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from finance.engine import FinancialInputs, compute_financial_model, export_financial_workbook
from inference.ollama_client import ollama_client
from presentations.generator import create_pptx, export_to_pdf
from retrieval.engine import retrieval_engine


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_json_safe(text: str, fallback: Dict[str, Any]) -> Dict[str, Any]:
    cleaned = text.strip()
    if "```" in cleaned:
        parts = cleaned.split("```")
        for part in parts:
            candidate = part.strip()
            if candidate.lower().startswith("json"):
                candidate = candidate[4:].strip()
            if candidate.startswith("{"):
                cleaned = candidate
                break
    # Extract outermost JSON object if surrounded by prose
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    out = dict(fallback)
    out["_parse_warning"] = "Model output was not valid JSON; fallback template applied."
    return out


def create_workflow(
    title: str,
    mode: str,
    prompt_text: str,
    finance_inputs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    wf_id = str(uuid.uuid4())
    now = _now()
    fin = finance_inputs or FinancialInputs(business_name=title[:40]).__dict__
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO nec_workflows (id, title, mode, prompt_text, current_stage, stages_json, approved_stages_json, finance_inputs_json, slides_json, updated_at, created_at)
            VALUES (?, ?, ?, ?, 1, '{}', '[]', ?, '[]', ?, ?)
            """,
            (wf_id, title, mode, prompt_text, json.dumps(fin), now, now),
        )
    return get_workflow(wf_id)


def list_workflows(limit: int = 20) -> List[Dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, title, mode, current_stage, approved_stages_json, updated_at FROM nec_workflows ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["approved_stages"] = json.loads(d.pop("approved_stages_json", "[]"))
            out.append(d)
        return out


def get_workflow(workflow_id: str) -> Dict[str, Any]:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM nec_workflows WHERE id = ?", (workflow_id,)).fetchone()
        if not row:
            raise KeyError(f"Workflow not found: {workflow_id}")
        d = dict(row)
        d["stages"] = json.loads(d.pop("stages_json", "{}"))
        d["approved_stages"] = json.loads(d.pop("approved_stages_json", "[]"))
        d["finance_inputs"] = json.loads(d.pop("finance_inputs_json", "{}"))
        d["slides"] = json.loads(d.pop("slides_json", "[]"))
        return d


def _save_workflow(wf: Dict[str, Any]) -> Dict[str, Any]:
    with db.connect() as conn:
        conn.execute(
            """
            UPDATE nec_workflows
            SET current_stage = ?, stages_json = ?, approved_stages_json = ?, finance_inputs_json = ?, slides_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                wf["current_stage"],
                json.dumps(wf["stages"]),
                json.dumps(wf["approved_stages"]),
                json.dumps(wf["finance_inputs"]),
                json.dumps(wf["slides"]),
                _now(),
                wf["id"],
            ),
        )
    return wf


def run_stage(workflow_id: str, stage_num: int, model: Optional[str] = None) -> Dict[str, Any]:
    wf = get_workflow(workflow_id)
    hits = retrieval_engine.search(f"{wf['mode']} {wf['title']} {wf['prompt_text']}", top_k=5)
    local_ctx = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)
    citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]

    if stage_num == 1:
        prompt = (
            f"Challenge: {wf['title']}\nBrief: {wf['prompt_text']}\nLocal Sources:\n{local_ctx}\n\n"
            "Return JSON with keys: problem_understanding (string), underlying_issue (string), "
            "stakeholders (list of strings), local_research_insights (list of strings citing [filename, p.X])."
        )
        res = ollama_client.generate(prompt=prompt, model=model, json_mode=True, temperature=0.25)
        data = _parse_json_safe(res["response"], {
            "problem_understanding": res["response"][:500],
            "underlying_issue": "Root cause analysis pending review.",
            "stakeholders": ["Students", "E-Cell Team", "Sponsors", "Faculty"],
            "local_research_insights": [f"{c['filename']} (p.{c['page_number']})" for c in citations],
        })
        data["citations"] = citations
        wf["stages"]["1"] = data

    elif stage_num == 2:
        s1 = json.dumps(wf["stages"].get("1", {}))
        prompt = (
            f"Challenge: {wf['title']}\nStage 1 Analysis: {s1}\n\n"
            "Generate 3 distinct solution options, compare feasibility & impact, and select the strongest one. "
            "Return JSON with keys: solutions (list of {name, summary, feasibility_score_10, impact_score_10}), "
            "comparison_notes (string), selected_solution (string), selection_rationale (string)."
        )
        res = ollama_client.generate(prompt=prompt, model=model, json_mode=True, temperature=0.3)
        data = _parse_json_safe(res["response"], {
            "solutions": [
                {"name": "Option A (Lean Pilot)", "summary": "Low-cost campus pilot", "feasibility_score_10": 9, "impact_score_10": 8},
                {"name": "Option B (Partner-Led)", "summary": "Co-branded corporate track", "feasibility_score_10": 7, "impact_score_10": 9},
                {"name": "Option C (Digital-First)", "summary": "Self-serve platform", "feasibility_score_10": 8, "impact_score_10": 7},
            ],
            "comparison_notes": res["response"][:400],
            "selected_solution": "Option A + Partner Hybrid",
            "selection_rationale": "Balances high feasibility with strong measurable impact.",
        })
        wf["stages"]["2"] = data

    elif stage_num == 3:
        # Compute deterministic financial outcomes via finance/engine.py (never invented by LLM!)
        fin_inp = FinancialInputs(**{k: v for k, v in wf["finance_inputs"].items() if k in FinancialInputs.__dataclass_fields__})
        fin_model = compute_financial_model(fin_inp)
        fin_summary = fin_model["summary"]

        s2 = json.dumps(wf["stages"].get("2", {}))
        prompt = (
            f"Challenge: {wf['title']}\nSelected Solution: {s2}\n"
            f"Deterministic Financial Summary (DO NOT ALTER): {json.dumps(fin_summary)}\n\n"
            "Return JSON with keys: execution_roadmap (list of strings), budget_items (list of {item, cost_inr}), "
            "risks (list of {risk, mitigation}), kpis (list of strings)."
        )
        res = ollama_client.generate(prompt=prompt, model=model, json_mode=True, temperature=0.25)
        data = _parse_json_safe(res["response"], {
            "execution_roadmap": ["Weeks 1-2: Validation & Partnerships", "Weeks 3-6: Pilot Execution", "Weeks 7-12: Scale & Review"],
            "budget_items": [{"item": "Operations & Logistics", "cost_inr": 25000}, {"item": "Marketing & Outreach", "cost_inr": 15000}],
            "risks": [{"risk": "Low initial adoption", "mitigation": "Campus ambassador incentives"}],
            "kpis": ["Active users / attendees", "CAC <= benchmark", "Break-even within target horizon"],
        })
        data["financial_outcomes"] = fin_summary
        data["financial_scenarios"] = fin_model["scenarios"]
        wf["stages"]["3"] = data

    elif stage_num == 4:
        # Build editable 11-slide executive deck specification using real finance numbers
        s1 = wf["stages"].get("1", {})
        s2 = wf["stages"].get("2", {})
        s3 = wf["stages"].get("3", {})
        fin_sum = s3.get("financial_outcomes", {})
        if not fin_sum:
            fin_inp = FinancialInputs(**{k: v for k, v in wf["finance_inputs"].items() if k in FinancialInputs.__dataclass_fields__})
            fin_sum = compute_financial_model(fin_inp)["summary"]

        slides = [
            {"title": "1. Problem", "bullets": [str(s1.get("problem_understanding", wf["prompt_text"]))[:380], f"Root Cause: {str(s1.get('underlying_issue', ''))[:220]}"]},
            {"title": "2. Market Opportunity", "bullets": ["Bottom-up beachhead focus before broader expansion", "Grounded in local Knowledge Vault market-sizing frameworks"]},
            {"title": "3. Target Customer", "bullets": [f"Key Stakeholders: {', '.join(s1.get('stakeholders', ['Target Users'])[:5])}"]},
            {"title": "4. Proposed Solution", "bullets": [str(s2.get("selected_solution", "Selected Solution"))[:300], str(s2.get("selection_rationale", ""))[:260]]},
            {"title": "5. Business Model", "bullets": ["Clear value capture aligned with customer willingness to pay", f"Unit Contribution Margin: {fin_sum.get('contribution_margin', '--')} | Gross Margin: {fin_sum.get('gross_margin_pct', '--')}%"]},
            {"title": "6. Competitive Advantage", "bullets": [str(s2.get("comparison_notes", "Differentiated execution and local partnerships"))[:380]]},
            {
                "title": "7. Financial Projections (Verified Engine)",
                "bullets": [
                    f"12-Mo Revenue: {fin_sum.get('total_revenue', '--'):,}" if isinstance(fin_sum.get('total_revenue'), (int, float)) else "Revenue: --",
                    f"Net Profit: {fin_sum.get('total_net_profit', '--'):,}" if isinstance(fin_sum.get('total_net_profit'), (int, float)) else "Net Profit: --",
                    f"LTV:CAC = {fin_sum.get('ltv_cac_ratio', '--')}x | Payback = {fin_sum.get('payback_months', '--')} mo",
                    f"Break-Even: {fin_sum.get('breakeven_units_monthly', '--')} units/mo",
                ],
                "chart": {
                    "title": "Scenario Comparison (Total Revenue)",
                    "labels": ["Worst", "Base", "Best"],
                    "values": [
                        s3.get("financial_scenarios", {}).get("Worst", {}).get("total_revenue", 0),
                        s3.get("financial_scenarios", {}).get("Base", {}).get("total_revenue", fin_sum.get("total_revenue", 0)),
                        s3.get("financial_scenarios", {}).get("Best", {}).get("total_revenue", 0),
                    ],
                },
            },
            {"title": "8. Implementation", "bullets": [str(x) for x in s3.get("execution_roadmap", ["Phase 1: Pilot", "Phase 2: Scale"])[:5]]},
            {"title": "9. Risks", "bullets": [f"{r.get('risk', '')}: {r.get('mitigation', '')}" if isinstance(r, dict) else str(r) for r in s3.get("risks", [])[:5]]},
            {"title": "10. Impact", "bullets": [str(k) for k in s3.get("kpis", ["Measurable adoption & ROI"])[:5]]},
            {"title": "11. Closing Pitch", "bullets": [f"{wf['title']} — Ready for execution", "Clear milestones, verified unit economics, and risk-mitigated roadmap."]},
        ]
        wf["slides"] = slides
        wf["stages"]["4"] = {"slides_count": len(slides), "ready_for_review": True}
    else:
        raise ValueError("stage_num must be 1, 2, 3, or 4")

    wf["current_stage"] = stage_num
    return _save_workflow(wf)


def update_and_approve_stage(
    workflow_id: str,
    stage_num: int,
    edited_data: Dict[str, Any],
    approve: bool = True,
    finance_inputs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    wf = get_workflow(workflow_id)
    wf["stages"][str(stage_num)] = edited_data
    if finance_inputs:
        wf["finance_inputs"] = finance_inputs
    if approve and stage_num not in wf["approved_stages"]:
        wf["approved_stages"].append(stage_num)
        wf["approved_stages"].sort()
    if approve and stage_num < 4:
        wf["current_stage"] = stage_num + 1
    return _save_workflow(wf)


def export_workflow_deliverables(
    workflow_id: str,
    slides_override: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Explicitly export final PPTX, XLSX, and PDF after user review/approval."""
    wf = get_workflow(workflow_id)
    slides = slides_override or wf.get("slides", [])
    if not slides:
        wf = run_stage(workflow_id, 4)
        slides = wf["slides"]

    short = workflow_id[:6]
    pptx_res = create_pptx(
        title=wf["title"],
        subtitle=f"NEC Competition Deck | {wf['mode'].replace('_', ' ').title()}",
        slides_spec=slides,
        deck_type="nec_competition_deck",
        filename=f"nec_wf_{short}_deck",
    )

    fin_inp = FinancialInputs(**{k: v for k, v in wf["finance_inputs"].items() if k in FinancialInputs.__dataclass_fields__})
    fin_model = compute_financial_model(fin_inp)
    xlsx_path = export_financial_workbook(fin_model, filename=f"nec_wf_{short}_financials")
    pdf_res = export_to_pdf(Path(pptx_res["filepath"]))

    return {
        "workflow_id": workflow_id,
        "pptx": pptx_res,
        "xlsx_path": str(xlsx_path),
        "pdf": pdf_res,
    }
