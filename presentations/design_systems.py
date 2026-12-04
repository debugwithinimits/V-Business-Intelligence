"""42 Genuinely Distinct Offline Design Systems across 11 Presentation Domains."""
from __future__ import annotations

from typing import Any, Dict, List

from presentations.color_intelligence import ensure_readable_palette
from presentations.typography import discover_installed_fonts, resolve_safe_font


# (id, name, domain, tone, bg, surface, primary, accent, text, muted, title_font, body_font, cover_style, density_affinity)
_RAW_DESIGN_SYSTEMS = [
    # Investor & Startup (8)
    ("ds_obsidian_emerald", "Obsidian Emerald", "investor", "modern_bold", "#0B0F19", "#111827", "#10B981", "#F59E0B", "#F8FAFC", "#94A3B8", "Avenir Next", "Helvetica Neue", "split_hero", "medium"),
    ("ds_cobalt_venture", "Cobalt Venture", "startup", "futuristic", "#0F172A", "#1E293B", "#38BDF8", "#818CF8", "#F1F5F9", "#94A3B8", "Avenir Next", "Arial", "split_hero", "medium"),
    ("ds_terracotta_spark", "Terracotta Spark", "startup", "warm_consumer", "#FFFBF5", "#F5EFE6", "#C2410C", "#D97706", "#292524", "#78716C", "Georgia", "Helvetica Neue", "left_bar", "low"),
    ("ds_midnight_gold", "Midnight Luxury Gold", "investor", "luxury", "#0B0C10", "#16181F", "#D4AF37", "#F5E6B3", "#F8FAFC", "#A1A1AA", "Baskerville", "Avenir Next", "left_bar", "low"),
    ("ds_forest_lime", "ReLoop Forest & Lime", "startup", "sustainability", "#F7F5EE", "#FFFFFF", "#0D3B2E", "#A3E635", "#1F2421", "#4B5563", "Avenir Next", "Helvetica Neue", "split_hero", "medium"),
    ("ds_crimson_pitch", "Crimson Keynote", "investor", "high_impact", "#111115", "#1C1C22", "#EF4444", "#F97316", "#FAFAFA", "#A1A1AA", "Helvetica Neue", "Helvetica Neue", "top_banner", "low"),
    ("ds_nordic_ice", "Nordic Seed Clean", "startup", "minimal", "#F8FAFC", "#FFFFFF", "#0284C7", "#0F172A", "#0F172A", "#64748B", "Helvetica Neue", "Arial", "centered_minimal", "low"),
    ("ds_plum_horizon", "Plum Horizon", "investor", "visionary", "#13091F", "#211134", "#C084FC", "#F472B6", "#FAF5FF", "#C4B5FD", "Avenir Next", "Helvetica Neue", "split_hero", "medium"),

    # Consulting & Corporate (8)
    ("ds_mckinsey_navy", "McKinsey Classic Navy", "consulting", "executive", "#FFFFFF", "#F1F5F9", "#003A70", "#0072CE", "#0F172A", "#475569", "Georgia", "Helvetica Neue", "top_banner", "high"),
    ("ds_bcg_forest", "BCG Crisp Forest", "consulting", "analytical", "#F8FAFC", "#ECFDF5", "#065F46", "#10B981", "#064E3B", "#475569", "Georgia", "Arial", "left_bar", "high"),
    ("ds_bain_crimson", "Bain Strategy Red", "consulting", "decisive", "#FFFFFF", "#FEF2F2", "#991B1B", "#DC2626", "#111827", "#4B5563", "Georgia", "Helvetica Neue", "top_banner", "high"),
    ("ds_boardroom_slate", "Boardroom Slate", "corporate", "governance", "#F1F5F9", "#FFFFFF", "#1E293B", "#0EA5E9", "#0F172A", "#475569", "Palatino", "Helvetica Neue", "left_bar", "high"),
    ("ds_swiss_alabaster", "Swiss Alabaster", "consulting", "editorial", "#FAFAFA", "#FFFFFF", "#111827", "#DC2626", "#111827", "#6B7280", "Helvetica Neue", "Helvetica Neue", "centered_minimal", "medium"),
    ("ds_silver_exec", "Silver Executive", "corporate", "formal", "#F9FAFB", "#FFFFFF", "#374151", "#2563EB", "#111827", "#6B7280", "BigCaslon", "Arial", "top_banner", "medium"),
    ("ds_deep_harbor", "Deep Harbor Teal", "corporate", "enterprise", "#041C24", "#0A2B36", "#14B8A6", "#38BDF8", "#F0FDFA", "#99F6E4", "Avenir Next", "Helvetica Neue", "left_bar", "medium"),
    ("ds_graphite_amber", "Graphite & Amber", "consulting", "industrial", "#18181B", "#27272A", "#F59E0B", "#FB923C", "#FAFAFA", "#A1A1AA", "Helvetica Neue", "Arial", "top_banner", "high"),

    # Financial & Quantitative (6)
    ("ds_bloomberg_dark", "Terminal Amber Dark", "financial", "quantitative", "#090D16", "#111827", "#F59E0B", "#10B981", "#F8FAFC", "#94A3B8", "Menlo", "Helvetica Neue", "top_banner", "high"),
    ("ds_wallstreet_blue", "Wall Street Ledger", "financial", "institutional", "#FFFFFF", "#EFF6FF", "#1E3A8A", "#059669", "#0F172A", "#475569", "Georgia", "Arial", "top_banner", "high"),
    ("ds_fintech_mint", "Fintech Mint Crisp", "financial", "modern_finance", "#F8FAFC", "#ECFDF5", "#047857", "#0284C7", "#0F172A", "#475569", "Avenir Next", "Helvetica Neue", "left_bar", "high"),
    ("ds_ivory_treasury", "Ivory Treasury", "financial", "annual_report", "#FCFBF7", "#F3EFE4", "#1F2937", "#B45309", "#111827", "#6B7280", "Palatino", "Georgia", "centered_minimal", "high"),
    ("ds_cobalt_audit", "Cobalt Audit Grid", "financial", "compliance", "#F8FAFC", "#FFFFFF", "#1D4ED8", "#0D9488", "#0F172A", "#64748B", "Arial", "Arial", "top_banner", "high"),
    ("ds_obsidian_yield", "Obsidian Yield", "financial", "private_equity", "#0A0F1C", "#131B2E", "#60A5FA", "#34D399", "#F8FAFC", "#94A3B8", "Georgia", "Helvetica Neue", "left_bar", "high"),

    # Technology & Engineering (7)
    ("ds_cyber_cyan", "Cyber Telemetry Cyan", "technology", "futuristic", "#070B19", "#101935", "#06B6D4", "#A855F7", "#F1F5F9", "#94A3B8", "Avenir Next", "Arial", "split_hero", "medium"),
    ("ds_silicon_wafer", "Silicon Wafer Indigo", "engineering", "semiconductor", "#0B1021", "#151D3B", "#6366F1", "#22D3EE", "#F8FAFC", "#94A3B8", "Helvetica Neue", "Menlo", "split_hero", "high"),
    ("ds_apple_keynote", "Cupertino Minimal", "technology", "apple_minimal", "#FAFAFA", "#FFFFFF", "#111827", "#2563EB", "#111827", "#6B7280", "Helvetica Neue", "Helvetica Neue", "centered_minimal", "low"),
    ("ds_hardware_carbon", "Carbon Fiber Matte", "engineering", "robotics", "#111315", "#1C2024", "#FB923C", "#38BDF8", "#F8FAFC", "#9CA3AF", "Avenir Next", "Helvetica Neue", "left_bar", "high"),
    ("ds_cloud_blueprint", "Cloud Blueprint", "engineering", "architecture", "#0F2942", "#163859", "#38BDF8", "#FBBF24", "#F0F9FF", "#BAE6FD", "Menlo", "Helvetica Neue", "top_banner", "high"),
    ("ds_quantum_violet", "Quantum Violet", "technology", "deep_tech", "#0D0B1A", "#191533", "#8B5CF6", "#06B6D4", "#F5F3FF", "#C4B5FD", "Avenir Next", "Helvetica Neue", "split_hero", "medium"),
    ("ds_clean_devops", "Clean DevOps Light", "technology", "developer", "#FFFFFF", "#F4F4F5", "#18181B", "#16A34A", "#18181B", "#52525B", "Menlo", "Arial", "left_bar", "medium"),

    # Academic, Scientific & Educational (7)
    ("ds_oxford_slate", "Oxford Scholarly Slate", "academic", "rigorous", "#F8FAFC", "#FFFFFF", "#1E3A5F", "#B45309", "#0F172A", "#475569", "Palatino", "Helvetica Neue", "top_banner", "high"),
    ("ds_mit_monograph", "MIT Technical Monograph", "scientific", "assertion_evidence", "#FFFFFF", "#F3F4F6", "#8C1515", "#1F2937", "#111827", "#4B5563", "Helvetica Neue", "Arial", "top_banner", "high"),
    ("ds_nature_journal", "Nature Print Editorial", "scientific", "research", "#FCFBF9", "#F3F0EA", "#0F4C5C", "#E36414", "#18181B", "#52525B", "Georgia", "Helvetica Neue", "centered_minimal", "high"),
    ("ds_cambridge_parchment", "Cambridge Parchment", "academic", "humanities", "#FDFBF7", "#F5F0E6", "#581C87", "#B45309", "#1F2937", "#6B7280", "Baskerville", "Georgia", "centered_minimal", "medium"),
    ("ds_chalkboard_stem", "STEM Dark Lab", "educational", "classroom", "#0F1F1C", "#162C27", "#34D399", "#FBBF24", "#ECFDF5", "#A7F3D0", "Avenir Next", "Helvetica Neue", "left_bar", "medium"),
    ("ds_campus_bright", "Campus Lecture Bright", "educational", "pedagogical", "#FFFFFF", "#EFF6FF", "#2563EB", "#F59E0B", "#1E293B", "#64748B", "Helvetica Neue", "Arial", "left_bar", "medium"),
    ("ds_biotech_teal", "Biotech Genomic Teal", "scientific", "life_sciences", "#F0FDFA", "#FFFFFF", "#0F766E", "#0284C7", "#134E4A", "#475569", "Avenir Next", "Helvetica Neue", "top_banner", "high"),

    # Creative, Editorial & Marketing (6)
    ("ds_editorial_vogue", "Editorial Monograph", "creative", "magazine", "#FAF8F5", "#F2ECE4", "#18181B", "#BE123C", "#18181B", "#52525B", "Bodoni 72 OS", "Helvetica Neue", "centered_minimal", "low"),
    ("ds_cinematic_amber", "Cinematic Widescreen", "creative", "storytelling", "#09090B", "#18181B", "#F97316", "#EAB308", "#FAFAFA", "#A1A1AA", "Avenir Next", "Helvetica Neue", "split_hero", "low"),
    ("ds_pastel_sage", "Pastel Sage Studio", "creative", "wellness_brand", "#F7F9F7", "#ECF3EE", "#2F6F5E", "#D97757", "#1F2937", "#64748B", "Georgia", "Avenir Next", "centered_minimal", "low"),
    ("ds_coral_launch", "Coral Product Launch", "creative", "marketing", "#FFFBF5", "#FEF2E8", "#EA580C", "#0D9488", "#292524", "#78716C", "Avenir Next", "Helvetica Neue", "split_hero", "low"),
    ("ds_bauhaus_primary", "Bauhaus Geometric", "creative", "art_direction", "#F8F7F2", "#FFFFFF", "#1D4ED8", "#DC2626", "#111827", "#4B5563", "Helvetica Neue", "Helvetica Neue", "left_bar", "low"),
    ("ds_neon_night", "Neon Night Media", "creative", "entertainment", "#0A0614", "#160F29", "#EC4899", "#22D3EE", "#FDF2F8", "#C084FC", "Avenir Next", "Helvetica Neue", "split_hero", "low"),
]


def _build_design_systems() -> List[Dict[str, Any]]:
    installed = discover_installed_fonts(250)
    systems: List[Dict[str, Any]] = []
    for row in _RAW_DESIGN_SYSTEMS:
        (sid, name, domain, tone, bg, surf, prim, acc, fg, muted, tfont, bfont, cover, density) = row
        pal = ensure_readable_palette({
            "bg_hex": bg,
            "surface_hex": surf,
            "primary_hex": prim,
            "accent_hex": acc,
            "text_hex": fg,
            "muted_hex": muted,
        })
        safe_tf = resolve_safe_font(tfont, installed)
        safe_bf = resolve_safe_font(bfont, installed)
        systems.append({
            "id": sid,
            "theme_id": sid,
            "name": name,
            "theme_name": name,
            "style_id": sid,
            "style_name": name,
            "domain": domain,
            "tone": tone,
            "visual_system": f"{domain.title()} / {tone.replace('_', ' ').title()}",
            "cover_style": cover,
            "header_style": "underline",
            "data_density_affinity": density,
            "title_font": safe_tf,
            "body_font": safe_bf,
            "requested_fonts": [tfont, bfont],
            "font_substituted": (safe_tf != tfont or safe_bf != bfont),
            **pal,
        })
    return systems


DESIGN_SYSTEMS: List[Dict[str, Any]] = _build_design_systems()
DESIGN_SYSTEM_BY_ID: Dict[str, Dict[str, Any]] = {d["id"]: d for d in DESIGN_SYSTEMS}


def select_context_aware_design_system(
    topic: str,
    category: str,
    audience: str = "",
    purpose: str = "",
    data_density: str = "medium",
    slide_count: int = 8,
) -> Dict[str, Any]:
    """Select the best-matching design system based on topic, audience, purpose, density & length."""
    txt = f"{topic} {category} {audience} {purpose}".lower()
    domain_map = {
        "investor_pitch": "investor",
        "academic_technical": "academic",
        "financial_analysis": "financial",
        "business_strategy": "consulting",
        "technology_overview": "technology",
        "scientific_research": "scientific",
    }
    target_domain = domain_map.get(category, "corporate")
    if any(k in txt for k in ("engineering", "architecture", "semiconductor", "robotics", "hardware")):
        target_domain = "engineering"
    elif any(k in txt for k in ("student", "lecture", "classroom", "course", "teaching")):
        target_domain = "educational"
    elif any(k in txt for k in ("brand", "launch", "creative", "campaign", "storytelling", "apple")):
        target_domain = "creative"

    candidates = [d for d in DESIGN_SYSTEMS if d["domain"] == target_domain]
    if not candidates:
        candidates = DESIGN_SYSTEMS

    # Score by tone, keyword fit, and data density
    scored: List[tuple[int, Dict[str, Any]]] = []
    for d in candidates:
        sc = 0
        if d["data_density_affinity"] == data_density:
            sc += 3
        if any(w in txt for w in d["tone"].split("_")):
            sc += 4
        if any(w in txt for w in d["name"].lower().split()):
            sc += 5
        # Deterministic tie-breaker so distinct topics choose varied systems
        tie = (sum(ord(c) for c in topic) + slide_count) % len(candidates)
        if candidates.index(d) == tie:
            sc += 2
        scored.append((sc, d))

    scored.sort(key=lambda x: x[0], reverse=True)
    return dict(scored[0][1])
