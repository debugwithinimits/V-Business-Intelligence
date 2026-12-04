"""108 Reusable Slide Layout Compositions across 12 Structural Families."""
from __future__ import annotations

from typing import Any, Dict, List


_FAMILIES = [
    ("hero_cover", "hero_cover", "low", ["left_bar_classic", "split_hero_dark", "centered_minimal", "top_banner_exec", "diagonal_band", "asymmetric_frame", "editorial_title", "bold_statement_cover", "clean_academic_cover"]),
    ("big_number", "big_number", "low", ["hero_stat_left", "stat_with_context", "pct_impact_callout", "currency_milestone", "ratio_emphasis", "growth_multiplier", "cost_reduction_hero", "adoption_stat", "single_metric_focus"]),
    ("kpi_strip", "kpi_strip", "medium", ["three_kpi_cards", "kpi_plus_narrative", "unit_economics_strip", "traction_triad", "financial_pulse", "operational_metrics", "market_sizing_triad", "adoption_kpis", "ask_allocation_triad"]),
    ("chart_analysis", "chart_analysis", "high", ["column_growth_right", "bar_comparison_right", "line_trend_right", "pie_share_right", "financial_forecast_chart", "margin_bridge_chart", "adoption_curve", "segment_breakdown", "benchmark_chart"]),
    ("comparison_table", "comparison_table", "high", ["competitive_matrix", "tam_sam_som_table", "pricing_tiers_table", "feature_benchmark", "scenario_sensitivity_table", "before_after_table", "vendor_evaluation", "quarterly_pnl_table", "risk_mitigation_table"]),
    ("diagram_flow", "diagram_flow", "medium", ["four_stage_process", "circular_loop_flow", "value_chain_steps", "data_pipeline_flow", "customer_journey_flow", "refurbishment_workflow", "architecture_pipeline", "onboarding_sequence", "supply_chain_flow"]),
    ("pyramid_funnel", "pyramid_funnel", "medium", ["four_tier_pyramid", "gtm_conversion_funnel", "maslow_value_pyramid", "market_penetration_funnel", "strategy_hierarchy", "cost_stack_pyramid", "user_acquisition_funnel", "risk_layer_pyramid", "okr_cascade"]),
    ("timeline_roadmap", "timeline_roadmap", "medium", ["quarterly_roadmap", "three_year_horizon", "product_release_timeline", "historical_evolution", "implementation_phases", "go_to_market_rollout", "funding_milestones", "research_schedule", "expansion_waves"]),
    ("two_column_cards", "two_column_cards", "medium", ["problem_vs_solution", "current_vs_future", "pros_vs_cons", "pillars_split", "hardware_vs_software", "supply_vs_demand", "hypothesis_vs_evidence", "risks_vs_mitigations", "dual_gtm_strategy"]),
    ("section_divider", "section_divider", "low", ["solid_accent_divider", "numbered_chapter_divider", "minimal_agenda_break", "executive_transition", "technical_deep_dive_break", "financial_section_break", "appendix_divider", "methodology_break", "conclusion_transition"]),
    ("executive_summary", "two_column_cards", "medium", ["pyramid_exec_summary", "board_briefing_card", "investment_thesis_card", "strategic_mandate", "key_takeaways_grid", "research_abstract_card", "quarterly_highlights", "policy_synthesis", "decision_memo_slide"]),
    ("closing_ask", "kpi_strip", "low", ["investment_ask_triad", "use_of_funds_summary", "call_to_action_close", "key_takeaways_close", "next_steps_governance", "partnership_invitation", "qa_discussion_anchor", "impact_commitment", "contact_and_ask"]),
]


def _build_layout_catalog() -> List[Dict[str, Any]]:
    catalog: List[Dict[str, Any]] = []
    for family, render_type, density, variants in _FAMILIES:
        for idx, var_name in enumerate(variants, start=1):
            catalog.append({
                "id": f"{family}__{var_name}",
                "family": family,
                "variant": var_name,
                "render_type": render_type,
                "density": density,
                "order_index": idx,
            })
    return catalog


LAYOUT_CATALOG: List[Dict[str, Any]] = _build_layout_catalog()
LAYOUT_BY_ID: Dict[str, Dict[str, Any]] = {l["id"]: l for l in LAYOUT_CATALOG}
