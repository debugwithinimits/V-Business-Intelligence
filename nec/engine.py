import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from finance.engine import FinancialInputs, compute_financial_model, export_financial_workbook
from inference.ollama_client import ollama_client
from presentations.generator import create_pptx, export_to_pdf
from retrieval.engine import retrieval_engine


CASES_PATH = Path(__file__).resolve().parent / "cases.json"


def load_practice_cases() -> List[Dict[str, Any]]:
    if not CASES_PATH.exists():
        return []
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))


def get_case_by_id(case_id: str) -> Optional[Dict[str, Any]]:
    for c in load_practice_cases():
        if c["id"] == case_id:
            return c
    return None


def solve_nec_challenge(
    prompt_text: str,
    mode: str = "case_solver",
    case_id: Optional[str] = None,
    case_title: Optional[str] = None,
    duration_minutes: int = 30,
    model: Optional[str] = None,
    generate_exports: bool = True,
) -> Dict[str, Any]:
    """Solve an NEC-style challenge and generate full strategy + PPTX + XLSX + PDF."""
    selected_case = get_case_by_id(case_id) if case_id else None
    effective_prompt = selected_case["prompt"] if selected_case else prompt_text
    effective_title = case_title or (selected_case["title"] if selected_case else "NEC Custom Challenge")

    # Retrieve relevant local business & NEC knowledge
    hits = retrieval_engine.search(f"{mode} {effective_title} {effective_prompt}", top_k=5)
    local_context = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

    system_prompt = (
        "You are V Business Intelligence NEC Battle Mode Strategist (IIT Bombay NEC preparation). "
        "You operate 100% OFFLINE using local knowledge only. Never invent official IIT Bombay NEC rules or judging criteria. "
        "Return a valid JSON object with these exact keys:\n"
        "problem_analysis (string),\n"
        "proposed_solution (string),\n"
        "execution_plan (list of strings),\n"
        "budget_items (list of objects with 'item' and 'cost_inr'),\n"
        "team_structure (list of strings),\n"
        "marketing_plan (list of strings),\n"
        "timeline (list of strings),\n"
        "kpis (list of strings),\n"
        "risk_analysis (list of strings)."
    )

    user_prompt = (
        f"Mode: {mode}\n"
        f"Time Limit: {duration_minutes} minutes\n"
        f"Challenge Title: {effective_title}\n"
        f"Challenge Brief: {effective_prompt}\n\n"
        f"Local Knowledge Context:\n{local_context or 'None'}\n\n"
        "Provide a crisp, competition-winning JSON response."
    )

    gen = ollama_client.generate(
        prompt=user_prompt,
        model=model,
        system=system_prompt,
        num_ctx=settings.DEFAULT_NUM_CTX,
        temperature=0.3,
        json_mode=True,
    )

    raw_resp = gen["response"].strip()
    if "```" in raw_resp:
        for part in raw_resp.split("```"):
            c = part.strip()
            if c.lower().startswith("json"):
                c = c[4:].strip()
            if c.startswith("{"):
                raw_resp = c
                break
    s_idx, e_idx = raw_resp.find("{"), raw_resp.rfind("}")
    if s_idx != -1 and e_idx > s_idx:
        raw_resp = raw_resp[s_idx : e_idx + 1]
    try:
        solution = json.loads(raw_resp)
    except json.JSONDecodeError:
        solution = {
            "_parse_warning": "Model output was not valid JSON; fallback template applied.",
            "problem_analysis": gen["response"][:800],
            "proposed_solution": "See problem analysis output.",
            "execution_plan": ["Phase 1: Validation", "Phase 2: Pilot Launch", "Phase 3: Scale"],
            "budget_items": [{"item": "Operations & Logistics", "cost_inr": 25000}, {"item": "Marketing", "cost_inr": 15000}],
            "team_structure": ["Lead Strategist", "Operations & Finance", "Sponsorship & Marketing"],
            "marketing_plan": ["Campus ambassador rollout", "Digital & alumni outreach"],
            "timeline": ["Weeks 1-2: Setup", "Weeks 3-6: Execution", "Weeks 7-8: Review"],
            "kpis": ["Target adoption >= 20%", "Budget variance <= 5%"],
            "risk_analysis": ["Low turnout -> Partner with clubs & offer incentives"],
        }

    output_files: List[Dict[str, str]] = []
    session_id = str(uuid.uuid4())
    short_id = session_id[:6]

    if generate_exports:
        # 1. Generate PPTX Presentation
        budget_rows = [["Budget Item", "Estimated Cost (INR)"]]
        for b in solution.get("budget_items", [])[:6]:
            if isinstance(b, dict):
                budget_rows.append([str(b.get("item", "Item")), str(b.get("cost_inr", 0))])

        slides_spec = [
            {"title": "1. Problem Analysis", "bullets": [str(solution.get("problem_analysis", ""))[:450]]},
            {"title": "2. Proposed Solution", "bullets": [str(solution.get("proposed_solution", ""))[:450]]},
            {"title": "3. Execution Plan & Timeline", "bullets": [str(x) for x in (solution.get("execution_plan", []) + solution.get("timeline", []))[:6]]},
            {"title": "4. Team & Marketing Strategy", "bullets": [str(x) for x in (solution.get("team_structure", []) + solution.get("marketing_plan", []))[:6]]},
            {"title": "5. Budget Breakdown", "table": budget_rows if len(budget_rows) > 1 else [["Item", "Cost"], ["Operations", "25000"]]},
            {"title": "6. KPIs & Risk Mitigation", "bullets": [str(x) for x in (solution.get("kpis", []) + solution.get("risk_analysis", []))[:6]]},
        ]
        pptx_res = create_pptx(
            title=effective_title,
            subtitle=f"NEC Battle Mode ({mode.replace('_', ' ').title()}) | {duration_minutes}m Sprint",
            slides_spec=slides_spec,
            deck_type="nec_submission",
            filename=f"nec_{short_id}_deck",
        )
        output_files.append({"type": "pptx", "filepath": pptx_res["filepath"]})

        # 2. Generate Financial & Budget Workbook (.xlsx)
        fin_model = compute_financial_model(
            FinancialInputs(business_name=effective_title[:40], currency="INR", months=12)
        )
        xlsx_path = export_financial_workbook(fin_model, filename=f"nec_{short_id}_financials")
        output_files.append({"type": "xlsx", "filepath": str(xlsx_path)})

        # 3. Export PDF via LibreOffice if available
        try:
            pdf_res = export_to_pdf(Path(pptx_res["filepath"]))
            output_files.append({"type": "pdf", "filepath": pdf_res["filepath"]})
        except Exception:
            pass

    db.save_nec_session(
        session_id=session_id,
        mode=mode,
        case_id=case_id,
        case_title=effective_title,
        duration_minutes=duration_minutes,
        solution=solution,
        output_files=output_files,
    )

    return {
        "session_id": session_id,
        "mode": mode,
        "case_title": effective_title,
        "duration_minutes": duration_minutes,
        "solution": solution,
        "citations": [{"filename": h["filename"], "page_number": h["page_number"]} for h in hits],
        "output_files": output_files,
        "tokens_per_sec": gen["tokens_per_sec"],
    }
