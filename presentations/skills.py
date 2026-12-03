"""Reusable local presentation intelligence skills for offline Ollama generation."""
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class PresentationSkill:
    category: str
    label: str
    default_slide_count: int
    narrative_arc: List[str]
    recommended_visuals: List[str]
    tone_guidelines: str
    density_rules: str
    preferred_theme_ids: List[str]


PRESENTATION_SKILLS: Dict[str, PresentationSkill] = {
    "investor_pitch": PresentationSkill(
        category="investor_pitch",
        label="Startup & Investor Pitch",
        default_slide_count=10,
        narrative_arc=[
            "Cover & Positioning",
            "Problem & Pain Point",
            "Solution & Product Value",
            "Market Opportunity (TAM/SAM/SOM)",
            "Business Model & Unit Economics",
            "Traction & Proof Points",
            "Competitive Landscape",
            "Go-to-Market Strategy",
            "Financial Projections",
            "Team & Funding Ask",
        ],
        recommended_visuals=["hero_cover", "kpi_strip", "chart_analysis", "comparison_table", "timeline_roadmap"],
        tone_guidelines="Sharp, investor-grade, outcome-oriented headlines. Lead every slide with the key insight.",
        density_rules="Max 4 bullets per card, <= 14 words per bullet. Quantify market size, CAC/LTV, and milestones cleanly.",
        preferred_theme_ids=["obsidian_emerald", "cobalt_venture", "warm_terracotta"],
    ),
    "academic_technical": PresentationSkill(
        category="academic_technical",
        label="Academic & Technical Lecture",
        default_slide_count=9,
        narrative_arc=[
            "Title & Learning Objectives",
            "Motivation & Real-World Context",
            "Foundational Principles",
            "Core Mechanism / Mathematical Model",
            "System Architecture / Workflow",
            "Empirical Benchmarks & Trade-offs",
            "Practical Applications",
            "Limitations & Open Challenges",
            "Key Takeaways & Further Reading",
        ],
        recommended_visuals=["hero_cover", "diagram_flow", "two_column_cards", "comparison_table", "chart_analysis"],
        tone_guidelines="Rigorous, pedagogical, structured from intuition to formal mechanism. Never fabricate citations.",
        density_rules="Clear definitions, step-by-step decomposition, max 4-5 concise points per panel.",
        preferred_theme_ids=["swiss_alabaster", "mckinsey_navy", "bcg_forest"],
    ),
    "financial_analysis": PresentationSkill(
        category="financial_analysis",
        label="Financial Analysis & Projections",
        default_slide_count=8,
        narrative_arc=[
            "Executive Financial Summary",
            "Key Financial KPIs & Drivers",
            "Revenue & Growth Trajectory",
            "Cost Structure & Margin Bridge",
            "Unit Economics & Working Capital",
            "Scenario & Sensitivity Comparison",
            "Cash Flow & Capital Allocation",
            "Strategic Risks & Recommendations",
        ],
        recommended_visuals=["hero_cover", "kpi_strip", "chart_analysis", "comparison_table", "two_column_cards"],
        tone_guidelines="Analytical, CFO-grade, chart-driven. Clearly separate verified figures from model assumptions.",
        density_rules="Every quantitative slide pairs a chart or table with 3 crisp executive takeaways.",
        preferred_theme_ids=["mckinsey_navy", "bcg_forest", "obsidian_emerald"],
    ),
    "business_strategy": PresentationSkill(
        category="business_strategy",
        label="Business Strategy & Consulting",
        default_slide_count=9,
        narrative_arc=[
            "Executive Mandate",
            "Market & Industry Context",
            "Core Strategic Challenge",
            "Strategic Pillars & Choices",
            "Operating Model & Value Chain",
            "Competitive Positioning Matrix",
            "Phased Execution Roadmap",
            "Financial & Operational KPIs",
            "Risk Mitigation & Governance",
        ],
        recommended_visuals=["hero_cover", "kpi_strip", "diagram_flow", "comparison_table", "timeline_roadmap"],
        tone_guidelines="MECE consulting structure (Pyramid Principle): action title summarizes the answer on top.",
        density_rules="Structured frameworks, 3-4 pillars max, crisp action verbs.",
        preferred_theme_ids=["bcg_forest", "mckinsey_navy", "swiss_alabaster"],
    ),
    "technology_overview": PresentationSkill(
        category="technology_overview",
        label="Technology, Industry & Architecture",
        default_slide_count=9,
        narrative_arc=[
            "Title & Strategic Thesis",
            "Macro Landscape & Inflection Point",
            "Architecture & Value Chain Stack",
            "Key Performance & Adoption Metrics",
            "Ecosystem & Policy Drivers",
            "Comparative Benchmark",
            "Bottlenecks & Supply Chain Risks",
            "Strategic Roadmap (3-5 Years)",
            "Executive Synthesis",
        ],
        recommended_visuals=["hero_cover", "diagram_flow", "chart_analysis", "comparison_table", "timeline_roadmap"],
        tone_guidelines="Modern, systems-thinking, visual and diagram-oriented.",
        density_rules="Break complex systems into 3-4 layered components or sequential stages.",
        preferred_theme_ids=["cobalt_venture", "obsidian_emerald", "mckinsey_navy"],
    ),
    "scientific_research": PresentationSkill(
        category="scientific_research",
        label="Scientific Research & Evidence",
        default_slide_count=8,
        narrative_arc=[
            "Research Title & Hypothesis",
            "Background & Knowledge Gap",
            "Experimental / Analytical Methodology",
            "Primary Quantitative Findings",
            "Comparative Evidence",
            "Mechanism & Interpretation",
            "Constraints & Sources of Error",
            "Conclusions & Future Work",
        ],
        recommended_visuals=["hero_cover", "diagram_flow", "chart_analysis", "comparison_table", "two_column_cards"],
        tone_guidelines="Objective, evidence-led, transparent about assumptions and uncertainty. No fabricated citations.",
        density_rules="Pair quantitative evidence with concise methodological notes.",
        preferred_theme_ids=["swiss_alabaster", "bcg_forest", "mckinsey_navy"],
    ),
}


def get_skill(category: str) -> PresentationSkill:
    return PRESENTATION_SKILLS.get(category, PRESENTATION_SKILLS["business_strategy"])
