"""Intelligent Template & Slide Layout Matcher."""
from typing import Any, Dict, List, Optional

from presentations.template_universe import LAYOUTS, THEMES, ThemeSpec


_ROLE_TO_LAYOUT_FAMILY = {
    "cover": "hero_cover",
    "summary": "executive_summary",
    "problem": "problem_statement",
    "market": "market_sizing",
    "competition": "competitor_matrix",
    "strategy": "swot_pestle",
    "business_model": "bmc_canvas",
    "customer": "customer_persona",
    "product": "product_architecture",
    "finance": "financial_dashboard",
    "unit_economics": "unit_economics",
    "revenue": "revenue_projection",
    "roadmap": "roadmap_timeline",
    "gantt": "gantt_schedule",
    "risk": "risk_matrix",
    "process": "process_diagram",
    "comparison": "before_after",
    "case_study": "case_study",
    "analytics": "data_chart_insight",
    "closing": "closing_cta",
}


def recommend_theme(
    purpose: str = "",
    audience: str = "",
    industry: str = "",
    context: str = "",
    formality: str = "",
    duration_minutes: int = 15,
    content_density: str = "medium",
    visual_identity: str = "",
) -> Dict[str, Any]:
    """Score all 50 themes against presentation brief and return top recommendation + alternatives."""
    brief = f"{purpose} {audience} {industry} {context} {visual_identity}".lower()
    want_dark = "dark" in visual_identity.lower() or "tech" in brief or "ai" in brief or "competition" in brief
    want_light = "light" in visual_identity.lower() or "consulting" in brief or "healthcare" in brief or "academic" in brief

    scored: List[tuple[float, ThemeSpec]] = []
    for theme in THEMES:
        score = 0.0
        cat_words = set(theme.category.lower().replace(",", "").split())
        for w in brief.split():
            if len(w) > 2 and w in theme.category.lower():
                score += 4.0
            if len(w) > 2 and w in theme.visual_system.lower():
                score += 3.0
            if len(w) > 2 and w in theme.name.lower():
                score += 2.0
        if formality and theme.formality.lower() == formality.lower():
            score += 3.5
        if want_dark and theme.is_dark:
            score += 2.0
        if want_light and not theme.is_dark:
            score += 2.0
        if "nec" in brief or "case" in brief:
            if "Case competitions" in theme.category:
                score += 5.0
        if "investor" in brief or "seed" in brief or "pitch" in brief:
            if "Startup" in theme.category:
                score += 4.0
        if "finance" in brief or "investment" in brief:
            if "Financial" in theme.category:
                score += 4.0
        scored.append((score, theme))

    scored.sort(key=lambda x: x[0], reverse=True)
    best = scored[0][1]
    return {
        "recommended_theme": best.to_dict(),
        "alternatives": [t.to_dict() for _, t in scored[1:4]],
        "recommended_slide_count": 7 if duration_minutes <= 5 else (11 if duration_minutes <= 15 else 15),
        "density": content_density,
    }


def _infer_slide_role(slide_title: str, slide_spec: Dict[str, Any], index: int, total: int) -> str:
    if slide_spec.get("layout_id"):
        return slide_spec["layout_id"]
    t = slide_title.lower()
    if index == 0 and "cover" in t:
        return "cover"
    if "summary" in t or "executive" in t:
        return "summary"
    if "problem" in t or "pain" in t:
        return "problem"
    if "market" in t or "tam" in t or "sam" in t or "opportunity" in t:
        return "market"
    if "competit" in t or "moat" in t or "advantage" in t:
        return "competition"
    if "swot" in t or "pestle" in t or "porter" in t:
        return "strategy"
    if "business model" in t or "canvas" in t:
        return "business_model"
    if "customer" in t or "persona" in t or "target" in t:
        return "customer"
    if "product" in t or "architecture" in t or "solution" in t:
        return "product"
    if "unit economic" in t or "cac" in t or "ltv" in t:
        return "unit_economics"
    if "revenue" in t or "projection" in t:
        return "revenue"
    if "financ" in t or "budget" in t or "p&l" in t:
        return "finance"
    if "gantt" in t:
        return "gantt"
    if "roadmap" in t or "implementation" in t or "timeline" in t:
        return "roadmap"
    if "risk" in t:
        return "risk"
    if "process" in t or "workflow" in t:
        return "process"
    if "before" in t or "after" in t or "compar" in t:
        return "comparison"
    if "case" in t or "impact" in t:
        return "case_study"
    if slide_spec.get("chart"):
        return "analytics"
    if index == total - 1 or "closing" in t or "thank" in t or "ask" in t:
        return "closing"
    return "summary"


def assign_slide_layouts(slides: List[Dict[str, Any]], content_density: str = "medium") -> List[Dict[str, Any]]:
    """Assign diverse, role-appropriate layouts to each slide without repeating the same layout consecutively."""
    variant_cycle = ["classic", "split_left", "three_column", "four_card", "chart_right", "split_right", "kpi_header"]
    if content_density == "high":
        variant_cycle = ["table_focus", "four_card", "split_left", "three_column", "kpi_header"]

    assigned: List[Dict[str, Any]] = []
    prev_layout = ""
    for idx, s in enumerate(slides):
        slide = dict(s)
        if slide.get("layout_id"):
            assigned.append(slide)
            prev_layout = slide["layout_id"]
            continue

        role = _infer_slide_role(slide.get("title", ""), slide, idx, len(slides))
        family = _ROLE_TO_LAYOUT_FAMILY.get(role, "executive_summary")
        variant = variant_cycle[idx % len(variant_cycle)]
        if slide.get("table"):
            variant = "table_focus"
        elif slide.get("chart"):
            variant = "chart_right" if idx % 2 == 0 else "chart_left"

        layout_id = f"{family}__{variant}"
        if layout_id == prev_layout:
            alt_variant = variant_cycle[(idx + 1) % len(variant_cycle)]
            layout_id = f"{family}__{alt_variant}"

        slide["layout_id"] = layout_id
        slide["role"] = role
        prev_layout = layout_id
        assigned.append(slide)
    return assigned
