"""AI Storytelling Engine: 10-beat narrative arc grounded in local Knowledge Vault & deterministic finance."""
import json
from typing import Any, Dict, List, Optional

from finance.engine import FinancialInputs, compute_financial_model
from inference.ollama_client import ollama_client
from presentations.matcher import assign_slide_layouts, recommend_theme
from retrieval.engine import retrieval_engine


NARRATIVE_BEATS = [
    ("opening", "Compelling Opening & Hook"),
    ("problem_definition", "Problem Definition"),
    ("supporting_evidence", "Supporting Evidence & Market Context"),
    ("insight_opportunity", "Key Insight & Market Opportunity"),
    ("solution_logic", "Solution Logic & Differentiation"),
    ("business_model", "Business Model & Unit Economics"),
    ("financial_viability", "Financial Viability (Verified Engine)"),
    ("execution_plan", "Execution Plan & Roadmap"),
    ("risks_mitigation", "Risks & Mitigation"),
    ("conclusion", "Convincing Conclusion & Call to Action"),
]


def build_story_deck(
    title: str,
    concept: str,
    purpose: str = "Investor Pitch",
    audience: str = "Seed Investors",
    industry: str = "Technology",
    context: str = "Startup Pitch",
    duration_minutes: int = 10,
    finance_inputs: Optional[Dict[str, Any]] = None,
    use_llm: bool = True,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a 10-beat narrative deck specification grounded in local sources and verified finance."""
    hits = retrieval_engine.search(f"{industry} {purpose} {concept}", top_k=4)
    citations = [f"{h['filename']} (p.{h['page_number']})" for h in hits]
    local_ctx = "\n".join(f"[{h['filename']}, p.{h['page_number']}] {h['text'][:250]}" for h in hits)

    fin_inp = FinancialInputs(**{k: v for k, v in (finance_inputs or {"business_name": title[:40]}).items() if k in FinancialInputs.__dataclass_fields__})
    fin_model = compute_financial_model(fin_inp)
    fin_sum = fin_model["summary"]

    theme_rec = recommend_theme(purpose=purpose, audience=audience, industry=industry, context=context, duration_minutes=duration_minutes)
    theme_id = theme_rec["recommended_theme"]["id"]

    beats_data: Dict[str, Any] = {}
    if use_llm:
        prompt = (
            f"Title: {title}\nPurpose: {purpose}\nAudience: {audience}\nIndustry: {industry}\nConcept: {concept}\n"
            f"Local Evidence:\n{local_ctx}\n\n"
            "Generate concise slide bullets (max 3 bullets per beat, <= 14 words each) for these keys:\n"
            "opening, problem_definition, supporting_evidence, insight_opportunity, solution_logic, "
            "business_model, execution_plan, risks_mitigation, conclusion.\n"
            "Return ONLY valid JSON mapping each key to a list of 2-3 short strings."
        )
        try:
            res = ollama_client.generate(prompt=prompt, model=model, json_mode=True, temperature=0.3)
            beats_data = json.loads(res["response"])
        except Exception:
            beats_data = {}

    def _b(key: str, fallback: List[str]) -> List[str]:
        val = beats_data.get(key)
        if isinstance(val, list) and val:
            return [str(x)[:110] for x in val[:4]]
        return fallback

    cite_tag = f"[Source: {citations[0]}]" if citations else "[Working Assumption]"
    slides = [
        {
            "title": "Executive Hook & Opportunity",
            "beat": "opening",
            "bullets": _b("opening", [f"{title}: solving a high-frequency pain in {industry} (Working Assumption)", f"Tailored for {audience} | {purpose}"]),
            "kpis": [{"label": "Target LTV:CAC", "value": f"{fin_sum['ltv_cac_ratio']}x"}, {"label": "Gross Margin", "value": f"{fin_sum['gross_margin_pct']}%"}],
            "notes": f"Open with a crisp hook tailored to {audience}.",
        },
        {
            "title": "Problem Definition",
            "beat": "problem_definition",
            "bullets": _b("problem_definition", [f"{concept[:100]} (Working Assumption)", "Current workarounds are fragmented and costly"]),
            "notes": "Define who suffers and how often the pain occurs.",
        },
        {
            "title": "Supporting Evidence & Market Context",
            "beat": "supporting_evidence",
            "bullets": _b("supporting_evidence", [f"Grounded in local research {cite_tag}", "Validated unit-economics principles apply directly"]),
            "citations": citations,
            "notes": f"Cite local evidence: {', '.join(citations[:2]) or 'Working assumptions'}.",
        },
        {
            "title": "Insight & Market Opportunity (TAM/SAM/SOM)",
            "beat": "insight_opportunity",
            "bullets": _b("insight_opportunity", [f"Bottom-up beachhead in {industry} {cite_tag}", "Clear wedge before horizontal expansion"]),
            "notes": "Explain why now and why our beachhead segment first.",
        },
        {
            "title": "Solution Logic & Differentiation",
            "beat": "solution_logic",
            "bullets": _b("solution_logic", ["Focused MVP solving the core job-to-be-done", "Defensible workflow and distribution advantage"]),
            "notes": "Connect solution directly back to the problem slide.",
        },
        {
            "title": "Business Model & Unit Economics",
            "beat": "business_model",
            "bullets": _b("business_model", [
                f"Price/Unit: {fin_inp.currency} {fin_inp.price_per_unit:,.0f} | Contribution Margin: {fin_sum['contribution_margin']:,.0f} (Verified Engine)",
                f"CAC: {fin_sum['cac']:,.0f} | LTV: {fin_sum['ltv']:,.0f} | Payback: {fin_sum['payback_months']} mo (Verified Engine)",
            ]),
            "notes": "Walk through pricing and unit-level profitability.",
        },
        {
            "title": "Financial Viability (Verified Engine)",
            "beat": "financial_viability",
            "bullets": [
                f"12-Month Revenue: {fin_inp.currency} {fin_sum['total_revenue']:,.0f} (Verified Engine)",
                f"Net Profit: {fin_inp.currency} {fin_sum['total_net_profit']:,.0f} | Break-Even: {fin_sum['breakeven_units_monthly']} units/mo (Verified Engine)",
            ],
            "chart": {
                "title": f"Scenario Revenue ({fin_inp.currency})",
                "unit": fin_inp.currency,
                "labels": ["Worst", "Base", "Best"],
                "values": [
                    fin_model["scenarios"]["Worst"]["total_revenue"],
                    fin_model["scenarios"]["Base"]["total_revenue"],
                    fin_model["scenarios"]["Best"]["total_revenue"],
                ],
            },
            "notes": "All figures computed deterministically by Financial Studio.",
        },
        {
            "title": "Execution Plan & Roadmap",
            "beat": "execution_plan",
            "bullets": _b("execution_plan", ["Phase 1 (M1-M3): Customer Discovery & Pilot", "Phase 2 (M4-M8): Paid Rollout & GTM", "Phase 3 (M9-M12): Scale & Partnerships"]),
            "notes": "Highlight near-term 90-day execution milestones.",
        },
        {
            "title": "Risks & Mitigation",
            "beat": "risks_mitigation",
            "bullets": _b("risks_mitigation", ["Adoption Risk -> Beachhead ambassador & pilot LOIs", "Margin Risk -> Strict CAC payback <= 12 months"]),
            "notes": "Show proactive awareness of top execution risks.",
        },
        {
            "title": "Conclusion & Call to Action",
            "beat": "conclusion",
            "bullets": _b("conclusion", [f"{title}: verified economics & clear roadmap", f"Next Step: Approve {purpose} milestone"]),
            "notes": "End with a crisp, memorable ask.",
        },
    ]

    slides = assign_slide_layouts(slides)
    return {
        "title": title,
        "subtitle": f"{purpose} | {audience}",
        "purpose": purpose,
        "audience": audience,
        "industry": industry,
        "theme_id": theme_id,
        "slides": slides,
        "narrative_beats": [b[0] for b in NARRATIVE_BEATS],
        "finance_summary": fin_sum,
        "citations": citations,
    }
