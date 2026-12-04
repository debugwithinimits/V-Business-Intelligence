"""NEC Advanced Track & E-Summit Competition Preparation Command Center."""
from __future__ import annotations

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from core.config import settings
from finance.engine import FinancialInputs, compute_financial_model
from inference.ollama_client import ollama_client
from nec.storage import (
    add_vault_entry,
    get_state,
    list_attempts,
    list_finals_runs,
    list_members,
    list_vault_entries,
    record_attempt,
    save_finals_run,
    set_state,
    upsert_member,
)
from retrieval.engine import retrieval_engine


RESTRICTION_MODES: Dict[str, Dict[str, Any]] = {
    "no_device_pen_paper": {
        "label": "No Laptop / Pen & Paper Only",
        "laptop_allowed": False,
        "internet_allowed": False,
        "ai_allowed": False,
        "enforcement_type": "procedural + post_submission_ai_only",
        "enforced_controls": [
            "AI solving is disabled in VBI during the simulated round; local Qwen only evaluates after submission."
        ],
        "procedural_controls": [
            "Physical absence of laptops, phones, and internet is procedural (honor-system / proctored), not hardware-enforced by VBI."
        ],
        "permitted_tools": ["Pen & paper only (no digital solving tools)"],
        "description": "Strict finals simulation: physical device/internet absence is procedural; VBI enforces zero AI solving during the task and uses local Qwen only after submission.",
    },
    "no_ai_no_internet": {
        "label": "Laptop Allowed (No AI, No Internet)",
        "laptop_allowed": True,
        "internet_allowed": False,
        "ai_allowed": False,
        "enforcement_type": "technical_ai_block + procedural_network_isolation",
        "enforced_controls": [
            "VBI provides no AI solving assistance during the simulated task; local Qwen is invoked only for post-submission judging."
        ],
        "procedural_controls": [
            "Actual OS-level internet/Wi-Fi isolation is procedural unless Wi-Fi/network is disabled on the host."
        ],
        "permitted_tools": ["Offline spreadsheets", "Local slide editor", "Offline calculator (no AI, no internet)"],
        "description": "Laptop allowed for offline spreadsheets/slides; VBI blocks AI solving during the task, while network isolation is procedural unless host Wi-Fi is off.",
    },
    "offline_vbi_allowed": {
        "label": "Offline VBI Practice (Local Qwen Allowed)",
        "laptop_allowed": True,
        "internet_allowed": False,
        "ai_allowed": True,
        "enforcement_type": "offline_local_vbi",
        "enforced_controls": [
            "VBI offline URL guard blocks external cloud APIs; all inference runs locally via Ollama."
        ],
        "procedural_controls": [],
        "permitted_tools": [
            "Local Qwen (Ollama)",
            "NEC Knowledge Vault (Local RAG)",
            "Financial Engine",
            "AI Presentation Creator",
        ],
        "description": "Practice & preparation mode using local offline VBI tools and local Qwen3.",
    },
}

ARENA_FORMATS: Dict[str, Dict[str, Any]] = {
    "corporate_duel": {
        "name": "Corporate Duel",
        "disclaimer": "Practice format based on historical examples (not a confirmed NEC 2026 official round).",
        "recommended_minutes": 20,
        "prompt": "Two rival firms compete for an enterprise contract under sudden regulatory and pricing shocks. Defend your market-entry and margin strategy.",
    },
    "ace_the_case": {
        "name": "Ace the Case",
        "disclaimer": "Practice format based on historical examples (not a confirmed NEC 2026 official round).",
        "recommended_minutes": 30,
        "prompt": "Diagnose a 14% EBITDA drop at a campus logistics startup across unit economics, fleet utilization, and pricing, then present a 90-day turnaround.",
    },
    "ipl_auction": {
        "name": "IPL Auction Strategy",
        "disclaimer": "Practice format based on historical examples (not a confirmed NEC 2026 official round).",
        "recommended_minutes": 25,
        "prompt": "Allocate a fixed INR 100 Cr purse across 15 squad slots under overseas caps, injury risk, and dynamic bidding inflation.",
    },
    "negotiation_bidding": {
        "name": "Negotiation & Bidding",
        "disclaimer": "Practice format based on historical examples (not a confirmed NEC 2026 official round).",
        "recommended_minutes": 20,
        "prompt": "Negotiate a co-branded title sponsorship and venue exclusivity deal with a conservative corporate sponsor while protecting E-Cell autonomy.",
    },
    "creative_advertising": {
        "name": "Creative Advertising",
        "disclaimer": "Practice format based on historical examples (not a confirmed NEC 2026 official round).",
        "recommended_minutes": 20,
        "prompt": "Design a viral, zero-paid-media campus campaign for a student fintech launch with clear CAC, hook, and distribution channels.",
    },
    "startup_pitching": {
        "name": "Startup Pitching",
        "disclaimer": "Practice format based on historical examples (not a confirmed NEC 2026 official round).",
        "recommended_minutes": 15,
        "prompt": "Deliver a sharp 5-minute investor pitch covering problem, solution, TAM/SAM/SOM math, unit economics, and 18-month milestones.",
    },
    "unpredictable_challenge": {
        "name": "Unpredictable Team Challenge",
        "disclaimer": "Practice format based on historical examples (not a confirmed NEC 2026 official round).",
        "recommended_minutes": 15,
        "prompt": "Mid-event crisis: key speaker cancels 3 hours before opening keynote and 30% of power/AV budget is cut. Re-plan live.",
    },
}

SURPRISE_CONSTRAINTS: List[str] = [
    "SURPRISE CONSTRAINT: Your primary revenue channel is capped at 50% capacity for 6 months; propose an immediate pivot.",
    "SURPRISE CONSTRAINT: Title sponsor withdraws 48 hours before launch, cutting available cash by 35%.",
    "SURPRISE CONSTRAINT: A competitor slashes prices by 40% across Tier-2 campuses; defend unit economics without burning cash.",
    "SURPRISE CONSTRAINT: Data-privacy audit requires 100% offline processing with zero third-party cloud APIs.",
    "SURPRISE CONSTRAINT: Team size is reduced by 25% due to exam schedules; reallocate critical roles immediately.",
]

ROLES_CATALOG = [
    "Team Captain / Synthesizer",
    "Strategy & Case Lead",
    "Finance & Unit Economics Lead",
    "E-Cell Operations & Logistics Lead",
    "Sponsorship & Partnerships Lead",
    "Marketing & Creative Lead",
    "Pitch & Storytelling Lead",
    "Backup / Rapid-Response Specialist",
]


def _safe_json(raw: str, fallback: Dict[str, Any]) -> Dict[str, Any]:
    txt = (raw or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    try:
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else fallback
    except Exception:
        m = re.search(r"\{[\s\S]*\}", txt)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
        return fallback


def _deterministic_rubric_score(submission: str) -> Dict[str, Any]:
    """Deterministic structural & numerical quality check independent of LLM mood."""
    txt = (submission or "").strip()
    words = len(txt.split())
    nums = re.findall(r"\b\d+(?:\.\d+)?%?\b", txt)
    has_assumptions = any(k in txt.lower() for k in ("assume", "assumption", "estimate", "projected", "basis", "source"))
    has_risks = any(k in txt.lower() for k in ("risk", "mitigat", "contingenc", "fallback", "downside"))
    has_structure = any(k in txt.lower() for k in ("1.", "phase", "step", "revenue", "cost", "margin", "cac", "ltv"))

    reasoning = min(10.0, 3.0 + (2.5 if words >= 60 else 1.0) + (2.5 if has_structure else 0.5) + (2.0 if has_risks else 0.0))
    numerical = min(10.0, 2.5 + min(5.0, len(nums) * 1.0) + (2.5 if any(k in txt.lower() for k in ("inr", "usd", "$", "%", "margin", "roi")) else 0.0))
    evidence = min(10.0, 3.0 + (3.5 if has_assumptions else 0.0) + min(3.5, len(nums) * 0.7))
    communication = min(10.0, 3.5 + (3.0 if 40 <= words <= 500 else 1.5) + (3.5 if "\n" in txt or "•" in txt or "-" in txt else 1.0))
    feasibility = min(10.0, 4.0 + (3.0 if has_risks else 0.5) + (3.0 if words >= 50 else 0.5))
    originality = min(10.0, 4.5 + (2.5 if words >= 70 else 0.5) + (3.0 if has_structure and has_risks else 1.0))

    unsupported: List[str] = []
    if len(nums) >= 2 and not has_assumptions:
        unsupported.append("Numeric claims provided without stating underlying assumptions or data sources.")
    if not has_risks:
        unsupported.append("Missing explicit downside risks or contingency plan.")
    if words < 35:
        unsupported.append("Response is too brief to defend before NEC finals judges.")

    return {
        "scores": {
            "reasoning": round(reasoning, 1),
            "originality": round(originality, 1),
            "feasibility": round(feasibility, 1),
            "numerical_accuracy": round(numerical, 1),
            "evidence": round(evidence, 1),
            "communication": round(communication, 1),
        },
        "unsupported_assumptions": unsupported,
        "word_count": words,
        "numeric_tokens_found": len(nums),
    }


# --- 1. Case Battle + 5. Judge Simulator ---
def evaluate_submission_with_judge(
    module: str,
    scenario_title: str,
    scenario_prompt: str,
    submission_text: str,
    member_ids: Optional[List[str]] = None,
    restriction_mode: str = "no_ai_no_internet",
    duration_seconds: int = 1800,
    use_llm: bool = True,
) -> Dict[str, Any]:
    """Evaluate a team/member answer using deterministic rubrics + local Qwen Judge Simulator."""
    det = _deterministic_rubric_score(submission_text)
    scores = dict(det["scores"])
    unsupported = list(det["unsupported_assumptions"])
    follow_ups = [
        "Which single assumption in your financial math would break unit economics first if off by 30%?",
        "How will your team execute this in the first 14 days with zero external funding?",
        "What is your immediate contingency if the primary partner pulls out?",
    ]
    verdict = "Deterministic rubric completed."

    if use_llm and ollama_client.is_healthy():
        sys_p = (
            "You are a tough IIT Bombay NEC Finals Judge. Evaluate the team's submission strictly and return ONLY JSON: "
            '{"scores": {"reasoning": 0-10, "originality": 0-10, "feasibility": 0-10, "numerical_accuracy": 0-10, "evidence": 0-10, "communication": 0-10}, '
            '"unsupported_assumptions": ["..."], "follow_up_questions": ["...", "...", "..."], "verdict": "2-sentence critique"}.'
        )
        usr_p = (
            f"Module: {module}\nScenario: {scenario_title}\nBrief: {scenario_prompt}\n"
            f"Team Submission:\n{submission_text[:2500]}\n\nReturn JSON only."
        )
        try:
            gen = ollama_client.generate(
                prompt=usr_p,
                model=settings.FAST_MODEL,
                system=sys_p,
                temperature=0.2,
                json_mode=True,
                think=False,
            )
            llm_j = _safe_json(gen.get("response", ""), {})
            if isinstance(llm_j.get("scores"), dict):
                for k in scores:
                    if k in llm_j["scores"]:
                        try:
                            val = max(0.0, min(10.0, float(llm_j["scores"][k])))
                            # Blend deterministic & Qwen judge 50/50 for stability
                            scores[k] = round((scores[k] + val) / 2.0, 1)
                        except (TypeError, ValueError):
                            pass
            if isinstance(llm_j.get("unsupported_assumptions"), list) and llm_j["unsupported_assumptions"]:
                unsupported = list(dict.fromkeys(unsupported + [str(x) for x in llm_j["unsupported_assumptions"]]))[:5]
            if isinstance(llm_j.get("follow_up_questions"), list) and llm_j["follow_up_questions"]:
                follow_ups = [str(x) for x in llm_j["follow_up_questions"]][:4]
            if llm_j.get("verdict"):
                verdict = str(llm_j["verdict"])
        except Exception:
            pass

    overall = round(sum(scores.values()) / len(scores) * 10.0, 1)  # 0..100 scale
    prev_attempts = [a for a in list_attempts(20) if a["scenario_title"] == scenario_title]
    delta = round(overall - prev_attempts[0]["overall_score"], 1) if prev_attempts else None

    feedback = {
        "verdict": verdict,
        "follow_up_questions": follow_ups,
        "improvement_delta": delta,
        "word_count": det["word_count"],
    }
    saved = record_attempt(
        module=module,
        scenario_title=scenario_title,
        member_ids=member_ids or [],
        restriction_mode=restriction_mode,
        duration_seconds=duration_seconds,
        submission_text=submission_text,
        scores=scores,
        overall_score=overall,
        unsupported_assumptions=unsupported,
        judge_feedback=feedback,
    )
    return {
        "attempt_id": saved["id"],
        "overall_score": overall,
        "scores": scores,
        "unsupported_assumptions": unsupported,
        "follow_up_questions": follow_ups,
        "verdict": verdict,
        "improvement_delta": delta,
    }


def generate_surprise_twist(case_prompt: str, use_llm: bool = False) -> Dict[str, Any]:
    idx = sum(ord(c) for c in case_prompt) % len(SURPRISE_CONSTRAINTS)
    twist = SURPRISE_CONSTRAINTS[idx]
    return {"twist": twist, "updated_prompt": f"{case_prompt}\n\n{twist}"}


# --- 2. E-Cell Operations Simulator (Reuses finance/engine.py) ---
def run_ecell_operations_plan(
    event_name: str,
    expected_footfall: int = 2500,
    ticket_price_inr: float = 299.0,
    sponsorship_target_inr: float = 350000.0,
    fixed_ops_cost_inr: float = 220000.0,
    team_size: int = 18,
    crisis_scenario: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministic E-Summit / E-Cell operations, budgeting, volunteer matrix & semester plan."""
    fin = compute_financial_model(FinancialInputs(
        business_name=event_name[:40],
        months=4,
        initial_cash=sponsorship_target_inr,
        starting_customers=max(100, expected_footfall),
        monthly_new_customers=0,
        monthly_churn_rate=0.0,
        price_per_unit=ticket_price_inr,
        variable_cost_per_unit=110.0,
        fixed_monthly_opex=fixed_ops_cost_inr,
        monthly_marketing_spend=40000.0,
    ))
    total_rev = round(expected_footfall * ticket_price_inr + sponsorship_target_inr, 2)
    total_cost = round(expected_footfall * 110.0 + fixed_ops_cost_inr + 80000.0, 2)
    net_surplus = round(total_rev - total_cost, 2)
    sponsorship_tiers = [
        {"tier": "Title Partner", "slots": 1, "ask_inr": round(sponsorship_target_inr * 0.45, 0), "deliverables": "Main stage naming, keynote slot, 1500+ student leads"},
        {"tier": "Gold Partner", "slots": 2, "ask_inr": round(sponsorship_target_inr * 0.20, 0), "deliverables": "Case competition branding, booth, judge seat"},
        {"tier": "Silver / Ecosystem Partner", "slots": 3, "ask_inr": round(sponsorship_target_inr * 0.05, 0), "deliverables": "Digital visibility, workshop co-host"},
    ]

    departments = [
        {"department": "Sponsorship & Corporate", "headcount": max(2, team_size // 5), "focus": "Title, gold/silver tiers, alumni MoUs"},
        {"department": "Events & Competition Ops", "headcount": max(3, team_size // 4), "focus": "Stage schedule, judge hospitality, room turnarounds"},
        {"department": "Marketing & Campus Outreach", "headcount": max(2, team_size // 5), "focus": "Ambassador network, reels, hostel activations"},
        {"department": "Logistics, AV & Contingencies", "headcount": max(2, team_size // 5), "focus": "Backup power, registration desks, crowd flow"},
        {"department": "Finance & Compliance", "headcount": max(2, team_size - (4 * max(2, team_size // 5))), "focus": "Reimbursements, GST/invoices, variance < 5%"},
    ]
    semester_plan = [
        {"phase": "Month 1 (Foundation)", "goals": "Recruit & train 15-20 core/backup members; lock campus calendar & seed alumni sponsors."},
        {"phase": "Month 2 (Ecosystem)", "goals": "Run 2 ideation sprints, 1 founder fireside, and mock Ace-the-Case qualifiers."},
        {"phase": "Month 3 (Flagship E-Summit)", "goals": "Execute flagship summit with strict contingency drills & sponsor ROI reporting."},
        {"phase": "Month 4 (Handover & Audit)", "goals": "Close accounts, archive playbooks in NEC Knowledge Vault, prep NEC finals squad."},
    ]
    return {
        "event_name": event_name,
        "budget_summary": {
            "expected_footfall": expected_footfall,
            "ticket_revenue_inr": round(expected_footfall * ticket_price_inr, 2),
            "sponsorship_target_inr": sponsorship_target_inr,
            "total_revenue_inr": total_rev,
            "total_cost_inr": total_cost,
            "net_surplus_inr": net_surplus,
            "break_even_tickets": fin["summary"]["breakeven_units_monthly"],
        },
        "sponsorship_tiers": sponsorship_tiers,
        "departments": departments,
        "crisis_contingency": crisis_scenario or "Sponsor shortfall (-30%): Activate tiered micro-sponsorships + trim non-core stage decor by 40%.",
        "semester_ecosystem_plan": semester_plan,
    }


# --- 4. Team Intelligence (15-20 Members) ---
def seed_team_roster(count: int = 18) -> List[Dict[str, Any]]:
    """Initialize an 18-member (15-20 range) NEC & E-Cell squad if fewer than 15 exist."""
    existing = list_members()
    if len(existing) >= 15:
        return existing
    n = max(15, min(20, count))
    sample_names = [
        "Aarav Sharma", "Ananya Iyer", "Rohan Kulkarni", "Diya Nair", "Kabir Mehta",
        "Sneha Joshi", "Vikramaditya Rao", "Priya Deshmukh", "Arjun Verma", "Meera Patel",
        "Siddharth Bose", "Kavya Menon", "Aditya Singhania", "Neha Bansal", "Karan Malhotra",
        "Ishita Roy", "Devansh Kapoor", "Tanvi Hegde", "Nikhil Joshi", "Riya Chatterjee",
    ]
    created: List[Dict[str, Any]] = []
    for i in range(n):
        primary = ROLES_CATALOG[i % len(ROLES_CATALOG)]
        backup = ROLES_CATALOG[(i + 3) % len(ROLES_CATALOG)]
        skills = {
            "strategy": 6 + (i % 4),
            "finance": 5 + ((i * 2) % 5),
            "pitching": 6 + ((i + 1) % 4),
            "operations": 6 + ((i + 2) % 4),
            "negotiation": 5 + ((i * 3) % 5),
            "leadership": 6 + ((i + 1) % 4),
        }
        m = upsert_member(
            name=sample_names[i],
            primary_role=primary,
            backup_role=backup,
            skills=skills,
            is_backup=(i >= 14),
            member_id=f"nec_m_{i+1:02d}",
        )
        created.append(m)
    return created


def get_persisted_rotation_step() -> int:
    try:
        return max(0, int(get_state("rotation_step", "0") or 0))
    except ValueError:
        return 0


def allocate_and_rotate_roles(
    rotation_step: Optional[int] = None,
    increment: bool = False,
) -> Dict[str, Any]:
    """Assign primary & backup competition pods across 15-20 members with persistent rotation."""
    members = list_members()
    if not members:
        members = seed_team_roster(18)

    if increment:
        step = get_persisted_rotation_step() + 1
        set_state("rotation_step", str(step))
    elif rotation_step is not None:
        step = max(0, int(rotation_step))
        set_state("rotation_step", str(step))
    else:
        step = get_persisted_rotation_step()

    assignments = []
    for idx, m in enumerate(members):
        assigned_role = ROLES_CATALOG[(idx + step) % len(ROLES_CATALOG)]
        backup_cover = ROLES_CATALOG[(idx + step + 4) % len(ROLES_CATALOG)]
        assignments.append({
            "member_id": m["id"],
            "name": m["name"],
            "assigned_role": assigned_role,
            "backup_cover": backup_cover,
            "is_backup_member": m["is_backup"],
            "avg_score": m["avg_score"],
        })
    return {"rotation_step": step, "team_size": len(members), "assignments": assignments}


# --- 6. Finals Simulator ---
def run_finals_simulation(
    title: str,
    restriction_mode: str,
    member_ids: List[str],
    round_submissions: List[Dict[str, str]],
    use_llm: bool = True,
) -> Dict[str, Any]:
    """Run a full multi-round mock competition with strict restriction mode & final report."""
    if restriction_mode not in RESTRICTION_MODES:
        restriction_mode = "no_ai_no_internet"
    mode_cfg = RESTRICTION_MODES[restriction_mode]

    # When AI is prohibited during solving, Qwen only acts as post-submission evaluator (never solver)
    round_results: List[Dict[str, Any]] = []
    for idx, rsub in enumerate(round_submissions, start=1):
        rtitle = rsub.get("round_title") or f"Finals Round {idx}"
        rprompt = rsub.get("prompt") or "Competition round challenge"
        sub_text = rsub.get("submission_text") or ""
        ev = evaluate_submission_with_judge(
            module="finals_simulator",
            scenario_title=rtitle,
            scenario_prompt=rprompt,
            submission_text=sub_text,
            member_ids=member_ids,
            restriction_mode=restriction_mode,
            duration_seconds=int(rsub.get("duration_seconds", 1800)),
            use_llm=use_llm,
        )
        round_results.append({"round": idx, "round_title": rtitle, **ev})

    avg_team_score = round(sum(r["overall_score"] for r in round_results) / max(1, len(round_results)), 1)
    dim_avgs: Dict[str, float] = {}
    for k in ("reasoning", "originality", "feasibility", "numerical_accuracy", "evidence", "communication"):
        dim_avgs[k] = round(sum(r["scores"][k] for r in round_results) / max(1, len(round_results)), 2)
    weakest = min(dim_avgs, key=lambda k: dim_avgs[k])

    report = {
        "overall_team_score": avg_team_score,
        "dimension_averages": dim_avgs,
        "weakest_dimension": weakest,
        "restriction_mode": restriction_mode,
        "restriction_label": mode_cfg["label"],
        "team_size": len(member_ids),
        "recommendation": f"Focus next drill on '{weakest}' under {mode_cfg['label']}.",
    }
    return save_finals_run(
        title=title,
        restriction_mode=restriction_mode,
        member_ids=member_ids,
        rounds=round_results,
        final_report=report,
    )


# --- 7. NEC Knowledge Vault (Reuses retrieval_engine) ---
def ingest_nec_knowledge(
    title: str,
    content: str,
    provenance: str = "historical_account",
    source_label: str = "Manual Entry",
) -> Dict[str, Any]:
    """Ingest NEC rules/accounts/submissions with strict provenance tagging into VBI Knowledge Vault."""
    allowed_prov = ("verified_official", "historical_account", "generated_practice")
    if provenance not in allowed_prov:
        raise ValueError(f"provenance must be one of {allowed_prov}")
    entry = add_vault_entry(title=title, provenance=provenance, source_label=source_label, preview=content)

    # Also write to local knowledge_library/nec_vault/ and index into retrieval_engine
    vault_dir = settings.KNOWLEDGE_LIBRARY_DIR / "nec_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", title.lower())[:40] or "nec_doc"
    doc_path = vault_dir / f"{provenance}__{safe_name}__{entry['id']}.txt"
    doc_path.write_text(
        f"TITLE: {title}\nPROVENANCE: {provenance}\nSOURCE: {source_label}\n\n{content}",
        encoding="utf-8",
    )
    try:
        retrieval_engine.index_file(doc_path, category=f"nec_{provenance}")
    except Exception:
        pass
    return {**entry, "filepath": str(doc_path)}


# --- 8. Competition Performance Dashboard ---
def get_performance_dashboard() -> Dict[str, Any]:
    members = list_members()
    attempts = list_attempts(30)
    finals = list_finals_runs(10)
    vault = list_vault_entries()

    dim_totals = {"reasoning": 0.0, "originality": 0.0, "feasibility": 0.0, "numerical_accuracy": 0.0, "evidence": 0.0, "communication": 0.0}
    if attempts:
        for a in attempts:
            for k in dim_totals:
                dim_totals[k] += float(a["scores"].get(k, 0.0))
        dim_avgs = {k: round(v / len(attempts), 2) for k, v in dim_totals.items()}
        weakest = min(dim_avgs, key=lambda k: dim_avgs[k])
    else:
        dim_avgs = dim_totals
        weakest = "numerical_accuracy"

    rec_map = {
        "numerical_accuracy": "Run Ace the Case with strict unit economics & break-even math.",
        "evidence": "Ingest verified data into NEC Knowledge Vault and practice Assumption Audits.",
        "communication": "Run a 15-minute Startup Pitching drill with Judge Simulator Q&A.",
        "feasibility": "Run E-Cell Operations Crisis & Contingency drill.",
        "reasoning": "Run Corporate Duel with Surprise Constraint injection.",
        "originality": "Run Creative Advertising & Unpredictable Challenge in Arena.",
    }
    return {
        "team_count": len(members),
        "active_members": sum(1 for m in members if not m["is_backup"]),
        "backup_members": sum(1 for m in members if m["is_backup"]),
        "attempts_count": len(attempts),
        "finals_runs_count": len(finals),
        "vault_entries_count": len(vault),
        "team_avg_score": round(sum(a["overall_score"] for a in attempts) / len(attempts), 1) if attempts else 0.0,
        "dimension_averages": dim_avgs,
        "weakest_dimension": weakest,
        "next_recommended_task": rec_map.get(weakest, rec_map["numerical_accuracy"]),
        "recent_attempts": attempts[:8],
        "members": members,
    }
