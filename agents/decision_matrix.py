"""Business Decision Comparison across 5+ competing models/strategies with transparent weighted scoring."""
from typing import Any, Dict, List, Optional


DEFAULT_WEIGHTS = {
    "profitability": 0.20,
    "capital_requirement": 0.15,  # higher = more capital-efficient
    "scalability": 0.15,
    "execution_difficulty": 0.15,  # higher = easier to execute
    "risk": 0.15,  # higher = lower risk
    "environmental_impact": 0.10,
    "evidence_strength": 0.10,
}


def compare_strategies(
    strategies: List[Dict[str, Any]],
    weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Rank 5+ strategies across 7 transparent criteria and explain winner & failure modes."""
    if len(strategies) < 5:
        raise ValueError("Provide at least 5 competing strategies for decision comparison.")

    w = weights or DEFAULT_WEIGHTS
    ranked = []
    for s in strategies:
        scores = s["scores"]
        weighted = sum(float(scores.get(k, 5.0)) * wt for k, wt in w.items())
        ranked.append({
            "name": s["name"],
            "summary": s["summary"],
            "scores": scores,
            "weighted_score": round(weighted, 2),
            "failure_modes": s.get("failure_modes", []),
        })

    ranked.sort(key=lambda x: x["weighted_score"], reverse=True)
    winner = ranked[0]
    runner_up = ranked[1]
    return {
        "weights": w,
        "ranked_strategies": ranked,
        "winner": winner,
        "why_winner_wins": (
            f"{winner['name']} ranks #1 ({winner['weighted_score']}/10 vs. {runner_up['weighted_score']}/10 for "
            f"{runner_up['name']}) by balancing unit profitability, capital efficiency, and verifiable environmental diversion."
        ),
        "what_could_make_it_fail": winner["failure_modes"],
    }


def campuscycle_five_strategies() -> Dict[str, Any]:
    """Compare 5 distinct commercialization strategies for Indian campus e-waste."""
    strategies = [
        {
            "name": "1. Campus Refurbish & Student Lease Hub (Hybrid)",
            "summary": "Collect campus/IT-lab devices via E-Cells, wipe & refurbish functional units for student leasing, and route non-reusable scrap to CPCB recyclers.",
            "scores": {"profitability": 8.5, "capital_requirement": 7.0, "scalability": 8.5, "execution_difficulty": 6.5, "risk": 7.0, "environmental_impact": 9.5, "evidence_strength": 7.5},
            "failure_modes": [
                "Refurbishment yield drops below 40% on collected batches.",
                "Student lease defaults or semester-end non-returns exceed 8%.",
                "Working capital tied up in spare parts before lease cash inflows.",
            ],
        },
        {
            "name": "2. B2B Authorized Recycler Brokerage",
            "summary": "Aggregate campus e-waste and earn a per-kg brokerage fee from CPCB/SPCB-authorized recyclers without refurbishing.",
            "scores": {"profitability": 4.5, "capital_requirement": 9.0, "scalability": 6.5, "execution_difficulty": 8.5, "risk": 8.0, "environmental_impact": 7.5, "evidence_strength": 7.0},
            "failure_modes": [
                "Thin per-kg margins fail to cover campus logistics and fixed OpEx.",
                "Low campus collection volume makes unit economics negative.",
            ],
        },
        {
            "name": "3. Campus Zero-Waste ESG Compliance SaaS",
            "summary": "Sell annual e-waste tracking, EPR audit, and ESG reporting software to university administrations.",
            "scores": {"profitability": 7.5, "capital_requirement": 8.5, "scalability": 7.0, "execution_difficulty": 5.0, "risk": 6.0, "environmental_impact": 6.5, "evidence_strength": 5.5},
            "failure_modes": [
                "6-12 month public-university procurement cycles exhaust seed cash.",
                "Campuses treat ESG reporting as a nice-to-have without physical pickup.",
            ],
        },
        {
            "name": "4. Peer-to-Peer Campus Used Electronics Marketplace",
            "summary": "Commission-only student-to-student marketplace for used laptops, calculators, and accessories.",
            "scores": {"profitability": 6.0, "capital_requirement": 9.5, "scalability": 8.0, "execution_difficulty": 7.0, "risk": 5.5, "environmental_impact": 7.0, "evidence_strength": 6.5},
            "failure_modes": [
                "Disintermediation (students transact off-platform via WhatsApp).",
                "No quality/warranty trust leads to buyer disputes.",
            ],
        },
        {
            "name": "5. OEM Trade-In & Corporate CSR Buyback Aggregator",
            "summary": "Partner with OEMs/CSR arms to run subsidized campus buyback drives.",
            "scores": {"profitability": 6.5, "capital_requirement": 7.5, "scalability": 6.0, "execution_difficulty": 5.5, "risk": 6.5, "environmental_impact": 8.0, "evidence_strength": 6.0},
            "failure_modes": [
                "Heavy dependence on 1-2 corporate CSR budgets causes revenue concentration.",
                "OEM restrictions limit mixed-brand device acceptance.",
            ],
        },
    ]
    return compare_strategies(strategies)
