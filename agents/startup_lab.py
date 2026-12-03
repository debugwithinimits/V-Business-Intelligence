import json
import uuid
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from inference.ollama_client import ollama_client
from retrieval.engine import retrieval_engine


STARTUP_MODULES: Dict[str, str] = {
    "ideation": "Generate 3 differentiated startup concepts with problem, target user, unfair advantage, and monetization.",
    "problem_discovery": "Conduct structured Problem Discovery: pain severity, frequency, current workarounds, and Mom Test interview questions.",
    "personas": "Build 2-3 detailed Customer Personas (demographics, jobs-to-be-done, pains, gains, willingness to pay, channels).",
    "validation": "Design a 14-day Customer Validation Plan (hypotheses, sample size, success thresholds, smoke test/concierge MVP).",
    "mvp": "Define the MVP Scope: core feature(s), what to exclude, tech/ops stack, build timeline, and key learning metrics.",
    "bmc": "Construct a complete 9-block Business Model Canvas (Segments, Value Prop, Channels, Relationships, Revenue, Key Resources, Activities, Partners, Costs).",
    "vpc": "Construct a Value Proposition Canvas (Customer Jobs, Pains, Gains vs Products, Pain Relievers, Gain Creators).",
    "tam_sam_som": "Estimate TAM, SAM, and SOM using both Bottom-Up (preferred) and Top-Down sanity checks, stating all assumptions clearly.",
    "competitor_analysis": "Perform a Competitor Matrix comparing direct, indirect, and substitute competitors on pricing, features, moat, and gaps.",
    "swot": "Develop a SWOT & TOWS Action Matrix (Strengths, Weaknesses, Opportunities, Threats + actionable strategic pairings).",
    "pestle": "Analyze Political, Economic, Social, Technological, Legal, and Environmental (PESTLE) macro factors.",
    "porters_five_forces": "Evaluate Porter's Five Forces (New Entrants, Buyer Power, Supplier Power, Substitutes, Rivalry) with intensity ratings.",
    "pricing": "Design a Pricing Strategy (value-based vs tiered, anchor pricing, price sensitivity, and unit margin impact).",
    "revenue_model": "Design the Revenue Model (streams, billing cadence, expansion levers, and key financial drivers).",
    "gtm": "Create a 90-day Go-To-Market (GTM) Plan (beachhead segment, acquisition channels, funnel metrics, partnerships).",
    "funding": "Outline a Funding Strategy (bootstrapping vs Indian grants like SISFS/NIDHI-PRAYAS vs Angel/Seed, use of funds, milestones).",
    "risk_assessment": "Build a Risk Register (Market, Tech, Regulatory, Operational, Financial risks with likelihood, impact, and mitigation).",
    "roadmap": "Create a 12-month Startup Execution Roadmap broken into Q1-Q4 milestones, KPIs, and hiring priorities.",
}


def run_startup_lab(
    startup_name: str,
    idea_description: str,
    module_type: str,
    target_market: str = "India",
    model: Optional[str] = None,
) -> Dict[str, Any]:
    if module_type not in STARTUP_MODULES:
        raise ValueError(f"Unknown startup module '{module_type}'. Valid: {list(STARTUP_MODULES.keys())}")

    instruction = STARTUP_MODULES[module_type]
    hits = retrieval_engine.search(f"{module_type} {idea_description} {target_market}", top_k=4)
    context = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

    system_prompt = (
        "You are V Business Intelligence Startup Strategist. Provide crisp, realistic, numbers-oriented "
        "startup analysis tailored to the target market. Cite local Knowledge Vault frameworks when used, "
        "and clearly label any market estimates as assumptions."
    )
    prompt = (
        f"Startup Name: {startup_name}\n"
        f"Target Market: {target_market}\n"
        f"Concept Description: {idea_description}\n\n"
        f"Task ({module_type.upper()}): {instruction}\n\n"
        f"Relevant Local Knowledge:\n{context or 'None'}\n\n"
        "Respond in clean, structured Markdown with tables and bullet points."
    )

    gen = ollama_client.generate(prompt=prompt, model=model, system=system_prompt, temperature=0.3)
    project_id = str(uuid.uuid4())
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = settings.OUTPUTS_DIR / f"startup_{module_type}_{project_id[:8]}.md"
    out_path.write_text(f"# {startup_name} — {module_type.replace('_', ' ').title()}\n\n{gen['response']}", encoding="utf-8")

    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO startup_projects (id, name, module_type, input_json, result_markdown, output_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            """,
            (
                project_id,
                startup_name,
                module_type,
                json.dumps({"idea": idea_description, "target_market": target_market}),
                gen["response"],
                str(out_path),
            ),
        )

    return {
        "project_id": project_id,
        "startup_name": startup_name,
        "module_type": module_type,
        "result_markdown": gen["response"],
        "output_path": str(out_path),
        "tokens_per_sec": gen["tokens_per_sec"],
    }
