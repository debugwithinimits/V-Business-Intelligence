"""Template Universe: 50 themes, 300 layouts, 100 infographics, 50 chart styles, 75 frameworks."""
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional


CATEGORIES: List[str] = [
    "Startup and investor pitch decks",
    "Business strategy and consulting",
    "Case competitions",
    "Corporate and executive presentations",
    "Market research and industry analysis",
    "Financial analysis and investment",
    "Product launches and product strategy",
    "Marketing and go-to-market",
    "Technology and AI",
    "Sustainability, ESG and social impact",
    "Education and research",
    "Operations and supply chain",
    "Healthcare and public services",
    "E-commerce and retail",
    "Real estate and infrastructure",
    "Nonprofit and social entrepreneurship",
]


@dataclass(frozen=True)
class ThemeSpec:
    id: str
    name: str
    category: str
    visual_system: str
    bg_hex: str
    surface_hex: str
    primary_hex: str
    accent_hex: str
    text_hex: str
    muted_hex: str
    title_font: str
    body_font: str
    cover_style: str  # "left_bar" | "split_hero" | "centered_minimal" | "diagonal_band" | "top_banner"
    header_style: str  # "underline" | "pill" | "minimal" | "sidebar_tag"
    is_dark: bool
    formality: str  # "executive" | "modern" | "editorial" | "technical" | "bold"
    chart_palette: tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# 50 distinct presentation themes across all 16 categories with genuinely varied visual systems
_THEME_DEFS = [
    # Startup & Investor Pitch Decks (4)
    ("obsidian_emerald", "Obsidian Emerald", "Startup and investor pitch decks", "Dark Fintech Terminal", "#0B0F19", "#111827", "#10B981", "#F59E0B", "#F8FAFC", "#94A3B8", "Helvetica Neue", "Helvetica Neue", "left_bar", "underline", True, "modern"),
    ("swiss_alabaster", "Swiss Alabaster", "Startup and investor pitch decks", "Light Swiss Editorial", "#FAFAFA", "#FFFFFF", "#111827", "#DC2626", "#111827", "#6B7280", "Georgia", "Helvetica Neue", "centered_minimal", "minimal", False, "editorial"),
    ("cobalt_venture", "Cobalt Venture", "Startup and investor pitch decks", "Deep Indigo SaaS", "#0F172A", "#1E293B", "#38BDF8", "#818CF8", "#F1F5F9", "#94A3B8", "Arial", "Arial", "split_hero", "pill", True, "modern"),
    ("warm_terracotta", "Warm Terracotta", "Startup and investor pitch decks", "Warm Consumer D2C", "#FFFBF5", "#F5EFE6", "#C2410C", "#D97706", "#292524", "#78716C", "Georgia", "Verdana", "diagonal_band", "underline", False, "bold"),

    # Business Strategy & Consulting (4)
    ("mckinsey_navy", "McKinsey Classic Navy", "Business strategy and consulting", "Top-Tier Strategy", "#FFFFFF", "#F1F5F9", "#003A70", "#0072CE", "#0F172A", "#475569", "Georgia", "Calibri", "top_banner", "underline", False, "executive"),
    ("bcg_forest", "BCG Forest Crisp", "Business strategy and consulting", "Clean Consulting Grid", "#F8FAFC", "#ECFDF5", "#065F46", "#10B981", "#064E3B", "#475569", "Calibri", "Calibri", "left_bar", "sidebar_tag", False, "executive"),
    ("slate_monolith", "Slate Monolith", "Business strategy and consulting", "Dark Boardroom", "#18181B", "#27272A", "#E4E4E7", "#A1A1AA", "#FAFAFA", "#A1A1AA", "Helvetica Neue", "Helvetica Neue", "centered_minimal", "minimal", True, "executive"),
    ("ivory_bain", "Ivory Crimson", "Business strategy and consulting", "Editorial Strategy", "#FFFDF9", "#F3F4F6", "#991B1B", "#B91C1C", "#1F2937", "#6B7280", "Georgia", "Arial", "top_banner", "underline", False, "executive"),

    # Case Competitions (3)
    ("iitb_champaign", "NEC Gold & Midnight", "Case competitions", "Competition High-Contrast", "#090D16", "#161E2E", "#F59E0B", "#10B981", "#F8FAFC", "#94A3B8", "Arial", "Arial", "diagonal_band", "pill", True, "bold"),
    ("case_sprint_blue", "Case Sprint Electric", "Case competitions", "Crisp Competition Deck", "#FFFFFF", "#EFF6FF", "#1D4ED8", "#F97316", "#0F172A", "#64748B", "Helvetica Neue", "Helvetica Neue", "split_hero", "sidebar_tag", False, "modern"),
    ("charcoal_amber", "Charcoal Amber", "Case competitions", "High-Impact Dark", "#111827", "#1F2937", "#FBBF24", "#34D399", "#F9FAFB", "#9CA3AF", "Verdana", "Arial", "left_bar", "underline", True, "bold"),

    # Corporate & Executive Presentations (3)
    ("graphite_platinum", "Graphite Platinum", "Corporate and executive presentations", "Executive Dark Slate", "#0F172A", "#1E293B", "#CBD5E1", "#38BDF8", "#F8FAFC", "#94A3B8", "Calibri", "Calibri", "top_banner", "minimal", True, "executive"),
    ("pearl_corporate", "Pearl Corporate", "Corporate and executive presentations", "Clean Light Enterprise", "#FFFFFF", "#F8FAFC", "#1E3A8A", "#0284C7", "#1E293B", "#64748B", "Calibri", "Calibri", "left_bar", "underline", False, "executive"),
    ("burgundy_board", "Burgundy Board", "Corporate and executive presentations", "Classic Formal", "#FAF8F5", "#F3EFEA", "#7F1D1D", "#B45309", "#1C1917", "#57534E", "Georgia", "Georgia", "centered_minimal", "minimal", False, "executive"),

    # Market Research & Industry Analysis (3)
    ("teal_analytics", "Teal Analytics", "Market research and industry analysis", "Data-Dense Light", "#F8FAFC", "#FFFFFF", "#0F766E", "#0EA5E9", "#0F172A", "#64748B", "Arial", "Arial", "top_banner", "sidebar_tag", False, "technical"),
    ("midnight_atlas", "Midnight Atlas", "Market research and industry analysis", "Dark Telemetry", "#090E1A", "#131C31", "#06B6D4", "#8B5CF6", "#E2E8F0", "#94A3B8", "Helvetica Neue", "Arial", "split_hero", "pill", True, "technical"),
    ("sandstone_report", "Sandstone Report", "Market research and industry analysis", "Research Monograph", "#FBF9F5", "#F3EFE6", "#374151", "#D97706", "#111827", "#6B7280", "Georgia", "Arial", "left_bar", "underline", False, "editorial"),

    # Financial Analysis & Investment (4)
    ("bloomberg_dark", "Terminal Amber", "Financial analysis and investment", "Dark Quant Terminal", "#05070B", "#0F141E", "#F59E0B", "#22C55E", "#F8FAFC", "#94A3B8", "Courier New", "Arial", "top_banner", "minimal", True, "technical"),
    ("wallstreet_steel", "Wall Street Steel", "Financial analysis and investment", "Institutional Light", "#FFFFFF", "#F1F5F9", "#0F172A", "#0369A1", "#0F172A", "#475569", "Georgia", "Calibri", "left_bar", "underline", False, "executive"),
    ("emerald_capital", "Emerald Capital", "Financial analysis and investment", "Private Equity Dark", "#071412", "#0D2420", "#10B981", "#FBBF24", "#ECFDF5", "#6EE7B7", "Georgia", "Arial", "centered_minimal", "underline", True, "executive"),
    ("silver_ledger", "Silver Ledger", "Financial analysis and investment", "Audit Minimal", "#F9FAFB", "#FFFFFF", "#334155", "#059669", "#0F172A", "#64748B", "Calibri", "Calibri", "top_banner", "sidebar_tag", False, "executive"),

    # Product Launches & Product Strategy (3)
    ("cupertino_light", "Cupertino Minimal", "Product launches and product strategy", "Ultra-Clean Keynote", "#FFFFFF", "#F5F5F7", "#1D1D1F", "#0071E3", "#1D1D1F", "#6E6E73", "Helvetica Neue", "Helvetica Neue", "centered_minimal", "minimal", False, "modern"),
    ("obsidian_keynote", "Obsidian Keynote", "Product launches and product strategy", "Dark Stage Launch", "#000000", "#141416", "#FFFFFF", "#3B82F6", "#F5F5F7", "#86868B", "Helvetica Neue", "Helvetica Neue", "centered_minimal", "minimal", True, "bold"),
    ("coral_product", "Coral Sprint", "Product launches and product strategy", "Vibrant SaaS Product", "#FFF5F5", "#FFFFFF", "#E11D48", "#6366F1", "#1F2937", "#6B7280", "Arial", "Arial", "split_hero", "pill", False, "modern"),

    # Marketing & Go-to-Market (3)
    ("electric_magenta", "Electric Campaign", "Marketing and go-to-market", "Bold Agency Dark", "#13091F", "#221038", "#EC4899", "#F59E0B", "#FDF2F8", "#C084FC", "Verdana", "Arial", "diagonal_band", "pill", True, "bold"),
    ("sunrise_growth", "Sunrise Growth", "Marketing and go-to-market", "Warm Funnel Light", "#FFFBEB", "#FFFFFF", "#EA580C", "#0D9488", "#1C1917", "#78716C", "Arial", "Arial", "split_hero", "sidebar_tag", False, "modern"),
    ("indigo_brand", "Indigo Brandbook", "Marketing and go-to-market", "Modern Studio", "#EEF2FF", "#FFFFFF", "#4338CA", "#EC4899", "#1E1B4B", "#6366F1", "Helvetica Neue", "Arial", "left_bar", "underline", False, "modern"),

    # Technology & AI (4)
    ("cyber_cyan", "Neural Cyan", "Technology and AI", "AI Systems Dark", "#030712", "#0F172A", "#06B6D4", "#A855F7", "#F8FAFC", "#94A3B8", "Courier New", "Arial", "split_hero", "pill", True, "technical"),
    ("deep_violet_ai", "Deep Violet AI", "Technology and AI", "Research Lab Dark", "#0D0B1A", "#191533", "#8B5CF6", "#10B981", "#F5F3FF", "#A78BFA", "Helvetica Neue", "Arial", "diagonal_band", "underline", True, "technical"),
    ("clean_cloud", "Cloud Architecture", "Technology and AI", "Technical Blueprint Light", "#F8FAFC", "#FFFFFF", "#2563EB", "#06B6D4", "#0F172A", "#64748B", "Arial", "Arial", "top_banner", "sidebar_tag", False, "technical"),
    ("matrix_green", "Matrix Compute", "Technology and AI", "Terminal Dark", "#06100A", "#0C1F14", "#22C55E", "#84CC16", "#ECFDF5", "#86EFAC", "Courier New", "Courier New", "left_bar", "minimal", True, "technical"),

    # Sustainability, ESG & Social Impact (3)
    ("moss_earth", "Moss & Earth", "Sustainability, ESG and social impact", "Organic ESG Light", "#F4F7F4", "#FFFFFF", "#15803D", "#CA8A04", "#14532D", "#4D7C0F", "Georgia", "Arial", "left_bar", "underline", False, "editorial"),
    ("solar_canopy", "Solar Canopy", "Sustainability, ESG and social impact", "Deep Forest Impact", "#051F14", "#0A3322", "#34D399", "#FBBF24", "#ECFDF5", "#A7F3D0", "Arial", "Arial", "split_hero", "pill", True, "modern"),
    ("ocean_esg", "Oceanic ESG", "Sustainability, ESG and social impact", "Clean Blue-Green", "#F0FDFA", "#FFFFFF", "#0F766E", "#0284C7", "#134E4A", "#5EEAD4", "Calibri", "Calibri", "top_banner", "sidebar_tag", False, "executive"),

    # Education & Research (3)
    ("oxford_serif", "Oxford Monograph", "Education and research", "Academic Serif", "#FDFBF7", "#F5F0E6", "#1E3A8A", "#B45309", "#1E293B", "#64748B", "Georgia", "Georgia", "centered_minimal", "underline", False, "editorial"),
    ("campus_slate", "Campus Slate", "Education and research", "University Dark", "#0F172A", "#1E293B", "#60A5FA", "#F59E0B", "#F8FAFC", "#94A3B8", "Georgia", "Arial", "left_bar", "underline", True, "editorial"),
    ("chalkboard_clean", "Seminar Crisp", "Education and research", "Clean Lecture Light", "#FFFFFF", "#F3F4F6", "#374151", "#2563EB", "#111827", "#6B7280", "Arial", "Arial", "top_banner", "minimal", False, "editorial"),

    # Operations & Supply Chain (3)
    ("industrial_amber", "Industrial Logistics", "Operations and supply chain", "Ops Control Dark", "#111318", "#1D212A", "#F97316", "#38BDF8", "#F8FAFC", "#9CA3AF", "Arial", "Arial", "top_banner", "sidebar_tag", True, "technical"),
    ("lean_six_sigma", "Lean Process Blue", "Operations and supply chain", "Manufacturing Light", "#F8FAFC", "#FFFFFF", "#0369A1", "#0D9488", "#0F172A", "#64748B", "Calibri", "Calibri", "left_bar", "underline", False, "technical"),
    ("cargo_slate", "Freight & Grid", "Operations and supply chain", "Structured Ops", "#F3F4F6", "#FFFFFF", "#1F2937", "#EA580C", "#111827", "#4B5563", "Verdana", "Arial", "diagonal_band", "minimal", False, "executive"),

    # Healthcare & Public Services (3)
    ("clinical_sky", "Clinical Sky", "Healthcare and public services", "Medical Clean Light", "#FFFFFF", "#F0F9FF", "#0284C7", "#10B981", "#0C4A6E", "#64748B", "Helvetica Neue", "Arial", "top_banner", "pill", False, "executive"),
    ("medtech_navy", "MedTech Precision", "Healthcare and public services", "Diagnostic Dark", "#081424", "#10233D", "#38BDF8", "#2DD4BF", "#F0F9FF", "#7DD3FC", "Arial", "Arial", "split_hero", "underline", True, "technical"),
    ("civic_trust", "Civic Public Trust", "Healthcare and public services", "Public Policy Light", "#F8FAFC", "#FFFFFF", "#1E40AF", "#047857", "#1E293B", "#475569", "Georgia", "Calibri", "left_bar", "underline", False, "editorial"),

    # E-commerce & Retail (3)
    ("boutique_noir", "Boutique Noir", "E-commerce and retail", "Luxury Retail Dark", "#0A0A0A", "#171717", "#E5E5E5", "#D4AF37", "#FAFAFA", "#A3A3A3", "Georgia", "Helvetica Neue", "centered_minimal", "minimal", True, "bold"),
    ("retail_pulse", "Retail Pulse", "E-commerce and retail", "D2C Commerce Light", "#FFFFFF", "#FFF7ED", "#EA580C", "#7C3AED", "#1C1917", "#78716C", "Helvetica Neue", "Arial", "split_hero", "pill", False, "modern"),
    ("mint_mart", "Mint Commerce", "E-commerce and retail", "Fresh Marketplace", "#F0FDF4", "#FFFFFF", "#059669", "#F59E0B", "#064E3B", "#6B7280", "Arial", "Arial", "diagonal_band", "sidebar_tag", False, "modern"),

    # Real Estate & Infrastructure (3)
    ("architect_stone", "Architect Stone", "Real estate and infrastructure", "Architectural Minimal", "#F5F5F4", "#FFFFFF", "#292524", "#B45309", "#1C1917", "#78716C", "Georgia", "Helvetica Neue", "split_hero", "minimal", False, "editorial"),
    ("skyline_steel", "Skyline Steel", "Real estate and infrastructure", "Infra Dark", "#0F172A", "#1E293B", "#94A3B8", "#F59E0B", "#F8FAFC", "#CBD5E1", "Arial", "Arial", "diagonal_band", "underline", True, "executive"),
    ("urban_blueprint", "Urban Blueprint", "Real estate and infrastructure", "Engineering Grid", "#EFF6FF", "#FFFFFF", "#1E3A8A", "#0284C7", "#0F172A", "#64748B", "Calibri", "Arial", "top_banner", "sidebar_tag", False, "technical"),

    # Nonprofit & Social Entrepreneurship (2 -> total 50!)
    ("ubuntu_warmth", "Ubuntu Warmth", "Nonprofit and social entrepreneurship", "Human-Centered Light", "#FFFBF5", "#FFFFFF", "#B45309", "#0F766E", "#292524", "#78716C", "Georgia", "Verdana", "left_bar", "pill", False, "editorial"),
    ("impact_horizon", "Impact Horizon", "Nonprofit and social entrepreneurship", "Social Venture Dark", "#0B1622", "#13263A", "#2DD4BF", "#F59E0B", "#F0FDFA", "#99F6E4", "Helvetica Neue", "Arial", "split_hero", "underline", True, "modern"),
]

THEMES: List[ThemeSpec] = [
    ThemeSpec(
        id=t[0], name=t[1], category=t[2], visual_system=t[3],
        bg_hex=t[4], surface_hex=t[5], primary_hex=t[6], accent_hex=t[7],
        text_hex=t[8], muted_hex=t[9], title_font=t[10], body_font=t[11],
        cover_style=t[12], header_style=t[13], is_dark=t[14], formality=t[15],
        chart_palette=(t[6], t[7], "#38BDF8" if t[14] else "#0284C7", "#A855F7" if t[14] else "#7C3AED"),
    )
    for t in _THEME_DEFS
]
THEME_BY_ID: Dict[str, ThemeSpec] = {t.id: t for t in THEMES}


# 300 Reusable Slide Layouts across 20 structural families x 15 distinct layout variants
_LAYOUT_FAMILIES = [
    ("hero_cover", "Hero Cover", "cover"),
    ("executive_summary", "Executive Summary", "summary"),
    ("problem_statement", "Problem Statement", "problem"),
    ("market_sizing", "Market Sizing (TAM/SAM/SOM)", "market"),
    ("competitor_matrix", "Competitor Matrix", "competition"),
    ("swot_pestle", "SWOT / PESTLE Grid", "strategy"),
    ("bmc_canvas", "Business Model Canvas", "business_model"),
    ("customer_persona", "Customer Persona", "customer"),
    ("product_architecture", "Product Architecture", "product"),
    ("financial_dashboard", "Financial Dashboard", "finance"),
    ("unit_economics", "Unit Economics", "finance"),
    ("revenue_projection", "Revenue Projection", "finance"),
    ("roadmap_timeline", "Execution Roadmap", "roadmap"),
    ("gantt_schedule", "Gantt Timeline", "roadmap"),
    ("risk_matrix", "Risk Assessment Matrix", "risk"),
    ("process_diagram", "Process & Workflow", "operations"),
    ("before_after", "Before / After Comparison", "comparison"),
    ("case_study", "Case Study Spotlight", "case_study"),
    ("data_chart_insight", "Data Chart + Insight", "analytics"),
    ("closing_cta", "Conclusion & Call to Action", "closing"),
]

_LAYOUT_VARIANTS = [
    "classic", "split_left", "split_right", "three_column", "four_card",
    "kpi_header", "dark_callout", "minimal_grid", "timeline_horizontal", "timeline_vertical",
    "table_focus", "chart_left", "chart_right", "spotlight_quote", "matrix_quadrant",
]

LAYOUTS: List[Dict[str, Any]] = []
for f_id, f_name, f_role in _LAYOUT_FAMILIES:
    for v_idx, v_name in enumerate(_LAYOUT_VARIANTS, start=1):
        LAYOUTS.append({
            "id": f"{f_id}__{v_name}",
            "name": f"{f_name} ({v_name.replace('_', ' ').title()})",
            "family": f_id,
            "role": f_role,
            "variant": v_name,
            "supports_chart": f_role in ("market", "finance", "analytics", "comparison"),
            "supports_table": f_role in ("competition", "finance", "risk", "roadmap", "business_model"),
        })
LAYOUT_BY_ID: Dict[str, Dict[str, Any]] = {l["id"]: l for l in LAYOUTS}


# 100 Infographic & Diagram Components (native PPTX vector shapes)
_INFOGRAPHIC_BASES = [
    ("funnel", "Conversion Funnel", "marketing"),
    ("concentric_circles", "TAM/SAM/SOM Concentric", "market"),
    ("chevron_process", "Chevron Process Flow", "operations"),
    ("pyramid", "Hierarchy Pyramid", "strategy"),
    ("flywheel", "Growth Flywheel", "growth"),
    ("quadrant_2x2", "2x2 Strategic Matrix", "strategy"),
    ("hub_spoke", "Hub & Spoke Ecosystem", "product"),
    ("milestone_track", "Milestone Track", "roadmap"),
    ("kpi_cards", "KPI Metric Cards", "finance"),
    ("comparison_vs", "Before vs After Split", "comparison"),
]
INFOGRAPHICS: List[Dict[str, Any]] = []
for b_id, b_name, b_cat in _INFOGRAPHIC_BASES:
    for steps in range(2, 12):  # 10 bases x 10 configurations = 100 components
        INFOGRAPHICS.append({
            "id": f"{b_id}_{steps}step",
            "name": f"{b_name} ({steps}-Element)",
            "base_type": b_id,
            "category": b_cat,
            "elements": steps,
        })


# 50 Chart Styles (native python-pptx Chart types + formatting presets)
_CHART_TYPES = [
    ("column_clustered", "Clustered Column"),
    ("column_stacked", "Stacked Column"),
    ("bar_clustered", "Horizontal Bar"),
    ("bar_stacked", "Stacked Horizontal Bar"),
    ("line_markers", "Line with Markers"),
    ("line_smooth", "Trend Line"),
    ("area_stacked", "Stacked Area"),
    ("pie_clean", "Pie Chart"),
    ("doughnut_kpi", "Doughnut KPI"),
    ("combo_bar_line", "Column + Target Comparison"),
]
_CHART_MODES = ["minimal", "data_labels", "executive_grid", "high_contrast", "annotated"]
CHART_STYLES: List[Dict[str, Any]] = []
for c_id, c_name in _CHART_TYPES:
    for m_name in _CHART_MODES:  # 10 x 5 = 50 chart styles
        CHART_STYLES.append({
            "id": f"{c_id}__{m_name}",
            "name": f"{c_name} ({m_name.replace('_', ' ').title()})",
            "chart_type": c_id,
            "style_mode": m_name,
        })


# 75 Business Framework Visualizations
_FRAMEWORK_NAMES = [
    "Business Model Canvas", "Value Proposition Canvas", "SWOT Matrix", "TOWS Action Matrix",
    "PESTLE Macro Scan", "Porter's Five Forces", "Ansoff Growth Matrix", "BCG Growth-Share Matrix",
    "McKinsey 7S Framework", "VRIO Resource Analysis", "Lean Canvas", "AARRR Pirate Metrics",
    "STP Positioning Map", "Customer Journey Map", "Empathy Map", "Jobs-to-be-Done Canvas",
    "Value Chain Analysis", "Balanced Scorecard", "OKR Alignment Tree", "RACI Responsibility Matrix",
    "Eisenhower Priority Grid", "Risk Impact-Likelihood Matrix", "TAM-SAM-SOM Funnel", "Unit Economics Bridge",
    "CAC Payback Waterfall",
]
_FRAMEWORK_VARIANTS = ["standard_grid", "executive_summary", "workshop_editable"]
FRAMEWORKS: List[Dict[str, Any]] = []
for fw in _FRAMEWORK_NAMES:
    slug = fw.lower().replace("'", "").replace(" ", "_").replace("-", "_")
    for fv in _FRAMEWORK_VARIANTS:  # 25 x 3 = 75 framework visualizations
        FRAMEWORKS.append({
            "id": f"{slug}__{fv}",
            "name": f"{fw} ({fv.replace('_', ' ').title()})",
            "framework": fw,
            "variant": fv,
        })


def universe_stats() -> Dict[str, Any]:
    return {
        "categories": len(CATEGORIES),
        "themes": len(THEMES),
        "layouts": len(LAYOUTS),
        "infographics": len(INFOGRAPHICS),
        "chart_styles": len(CHART_STYLES),
        "frameworks": len(FRAMEWORKS),
    }


def search_catalog(
    query: str = "",
    category: Optional[str] = None,
    kind: str = "themes",
    limit: int = 50,
) -> List[Dict[str, Any]]:
    q = query.strip().lower()
    if kind == "themes":
        items = [t.to_dict() for t in THEMES]
    elif kind == "layouts":
        items = LAYOUTS
    elif kind == "infographics":
        items = INFOGRAPHICS
    elif kind == "charts":
        items = CHART_STYLES
    elif kind == "frameworks":
        items = FRAMEWORKS
    else:
        raise ValueError(f"Unknown catalog kind: {kind}")

    results = []
    for item in items:
        if category and item.get("category") and item.get("category").lower() != category.lower():
            continue
        if q:
            haystack = " ".join(str(v) for v in item.values()).lower()
            if q not in haystack:
                continue
        results.append(item)
        if len(results) >= limit:
            break
    return results
