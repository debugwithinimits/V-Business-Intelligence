"""Comprehensive tests for Presentation Universe: discovery, licensing, matching, native PPTX, quality & 5 samples."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from app.server import app
from core.config import settings
from presentations.ingestion import LicenseRejectionError, ingest_template_asset, validate_asset_license
from presentations.matcher import assign_slide_layouts, recommend_theme
from presentations.quality_checker import audit_presentation
from presentations.slide_engine import (
    export_full_presentation_bundle,
    list_deck_versions,
    render_themed_pptx,
    save_deck_version,
)
from presentations.template_universe import search_catalog, universe_stats


def test_template_universe_counts_and_search():
    st = universe_stats()
    assert st["categories"] == 16
    assert st["themes"] >= 50
    assert st["layouts"] == 300
    assert st["infographics"] == 100
    assert st["chart_styles"] == 50
    assert st["frameworks"] == 75

    fintech_themes = search_catalog(query="Fintech", kind="themes")
    assert len(fintech_themes) >= 1
    case_themes = search_catalog(category="Case competitions", kind="themes")
    assert len(case_themes) >= 3


def test_license_enforcement_and_ingestion(tmp_path: Path):
    # Reject proprietary / unclear / non-commercial from bundled library
    ok1, _ = validate_asset_license("PROPRIETARY", True, True, True, is_bundled=True)
    assert ok1 is False
    ok2, _ = validate_asset_license("CC-BY-NC", True, True, False, is_bundled=True)
    assert ok2 is False
    ok3, _ = validate_asset_license("MIT", True, False, True, is_bundled=True)
    assert ok3 is False

    # Reject restricted user upload
    bad_json = tmp_path / "bad.json"
    bad_json.write_text('{"id": "bad_1", "name": "Bad"}', encoding="utf-8")
    with pytest.raises(LicenseRejectionError):
        ingest_template_asset(
            filepath=bad_json, title="Bad", source="Web", url="https://example.com",
            author="Anon", license_name="ALL RIGHTS RESERVED", is_bundled=False, user_owned=False
        )

    # Accept valid CC-BY-4.0 JSON theme and preserve attribution
    good_json = tmp_path / "good_theme.json"
    good_json.write_text(json.dumps({
        "id": "test_cc_theme", "name": "Test CC Theme",
        "bg_hex": "#FFFFFF", "primary_hex": "#0F766E", "text_hex": "#0F172A", "is_dark": False
    }), encoding="utf-8")
    rec = ingest_template_asset(
        filepath=good_json, title="Open Consulting Theme", source="OpenRepo",
        url="https://example.org/open", author="Jane Doe", license_name="CC-BY-4.0",
        attribution="Open Consulting Theme by Jane Doe (CC-BY-4.0)", is_bundled=False, user_owned=False
    )
    assert rec["format"] == "json"
    assert len(search_catalog(query="Test CC Theme", kind="themes")) == 1


def test_intelligent_matching_and_layout_diversity():
    rec = recommend_theme(purpose="NEC IIT Bombay Case Competition", audience="Judges", industry="AgriTech", formality="bold")
    assert rec["recommended_theme"]["id"] in ("iitb_champaign", "case_sprint_blue", "charcoal_amber")

    raw_slides = [
        {"title": "Problem Statement", "bullets": ["A", "B"]},
        {"title": "Market Opportunity (TAM/SAM/SOM)", "bullets": ["TAM 10B", "SOM 50M"]},
        {"title": "Execution Roadmap", "bullets": ["Q1", "Q2", "Q3"]},
        {"title": "Financial Projections", "bullets": ["Rev 100L"], "chart": {"title": "Revenue (INR)", "labels": ["Y1", "Y2"], "values": [10, 40]}},
    ]
    assigned = assign_slide_layouts(raw_slides)
    layout_ids = [s["layout_id"] for s in assigned]
    assert len(set(layout_ids)) == len(layout_ids)  # All slides get distinct layouts


def test_theme_switching_versioning_and_quality_checker():
    spec = {
        "deck_id": "test_ver_01",
        "title": "Theme Switch Test",
        "subtitle": "Validation",
        "theme_id": "obsidian_emerald",
        "slides": [
            {"title": "Problem", "bullets": ["High cost (Working Assumption)"], "notes": "Speaker note 1"},
            {"title": "Revenue (INR)", "bullets": ["INR 50L (Verified Engine)"], "chart": {"title": "Rev (INR Lakhs)", "unit": "INR Lakhs", "labels": ["Q1", "Q2"], "values": [10, 25]}},
        ],
    }
    res1 = render_themed_pptx(spec, filename="test_switch_dark")
    assert Path(res1["filepath"]).exists()
    assert res1["quality"]["dimensions"]["visual_quality"] >= 85
    assert res1["quality"]["quality_score"] >= 70

    # Verify native editable PPTX chart & notes
    prs = Presentation(res1["filepath"])
    assert any(shp.has_chart for shp in prs.slides[2].shapes)
    assert "Speaker note 1" in prs.slides[1].notes_slide.notes_text_frame.text

    # Switch theme without regenerating content
    spec["theme_id"] = "swiss_alabaster"
    res2 = render_themed_pptx(spec, filename="test_switch_light")
    assert res2["theme_name"] == "Swiss Alabaster"

    # Versioning
    v1 = save_deck_version("test_ver_01", spec, note="Switched to Swiss Alabaster")
    assert v1["version"] >= 1
    assert len(list_deck_versions("test_ver_01")) >= 1

    # Quality checker catches excessive text & missing chart units
    bad_spec = {
        "theme_id": "obsidian_emerald",
        "slides": [{"title": "Dense", "bullets": ["w " * 25] * 8, "chart": {"title": "Growth", "labels": ["A"], "values": [1]}}],
    }
    q = audit_presentation(deck_spec=bad_spec)
    assert q["quality_score"] < 90
    assert any(i["category"] == "excessive_text" for i in q["issues"])


def test_generate_five_diverse_sample_presentations():
    samples = [
        ("sample_01_fintech_seed", "obsidian_emerald", "PayPulse India — Seed Pitch", "B2B MSME Working Capital SaaS", [
            {"title": "The Problem", "bullets": ["MSMEs wait 45-60 days for invoice settlement (Working Assumption)", "High informal credit interest rates"]},
            {"title": "Market Opportunity (TAM/SAM/SOM)", "bullets": ["TAM: 63M Indian MSMEs (Source: MSME Reference)", "SOM: 25,000 Tier-2 wholesalers in Year 1"]},
            {"title": "Financial Projections", "bullets": ["Gross Margin: 75% | LTV:CAC = 4.2x (Verified Engine)"], "chart": {"title": "Revenue Forecast (INR Lakhs)", "unit": "INR Lakhs", "labels": ["Q1", "Q2", "Q3", "Q4"], "values": [12, 28, 55, 96]}},
        ]),
        ("sample_02_consulting_mckinsey", "mckinsey_navy", "Retail Supply Chain Turnaround", "Executive Board Strategy Review", [
            {"title": "Executive Summary", "bullets": ["Reduce stockouts by 35% via regional micro-hubs (Working Assumption)", "Payback period under 9 months"]},
            {"title": "SWOT & Risk Matrix", "bullets": ["Strength: 180 existing stores", "Weakness: Manual replenishment", "Opportunity: Quick-commerce fulfillment", "Threat: Fuel cost volatility"]},
            {"title": "Implementation Roadmap", "bullets": ["Month 1-2: WMS Audit", "Month 3-5: 3 Pilot Hubs", "Month 6-12: National Rollout"]},
        ]),
        ("sample_03_nec_case_comp", "iitb_champaign", "NEC Campus Innovation Hub", "IIT Bombay Case Competition Finals", [
            {"title": "Problem & Root Cause", "bullets": ["30+ campus patents remain uncommercialized (Working Assumption)", "No structured student-founder validation pipeline"]},
            {"title": "Proposed Process", "bullets": ["Scout Lab IP", "Match Student Founders", "Prototype Grant (SISFS/PRAYAS)", "Alumni Demo Day"]},
            {"title": "Budget & Impact", "table": [["Category", "Budget (INR)"], ["Prototyping", "1,50,000"], ["Demo Day", "50,000"]]},
        ]),
        ("sample_04_medtech_clinical", "clinical_sky", "Rural Tele-Diagnostics Network", "Healthcare & Public Services Rollout", [
            {"title": "Healthcare Access Gap", "bullets": ["40+ km travel for basic blood panels in rural blocks (Working Assumption)"]},
            {"title": "Before vs After Model", "bullets": ["Before: 2-day hospital trip", "Before: High out-of-pocket loss", "After: 15-min village kiosk", "After: Digital doctor consult"]},
            {"title": "Patient Volume Growth", "bullets": ["120 kiosks by Month 12"], "chart": {"title": "Monthly Tests (Thousands)", "unit": "Thousands", "labels": ["Q1", "Q2", "Q3", "Q4"], "values": [5, 14, 32, 60]}},
        ]),
        ("sample_05_esg_sustainability", "solar_canopy", "Zero-Waste Campus Packaging", "Sustainability & ESG Impact Venture", [
            {"title": "Environmental Problem", "bullets": ["40 kg/day single-use plastic per campus canteen (Working Assumption)"]},
            {"title": "Circular Process", "bullets": ["QR Steel Box Issue", "Canteen Meal", "Drop-off Bin", "Solar Wash & Sanitize"]},
            {"title": "Carbon & Cost Impact", "bullets": ["92% container return target", "Cost-neutral for vendors at INR 2/meal"]},
        ]),
    ]

    for fname, theme_id, title, sub, slides in samples:
        bundle = export_full_presentation_bundle(
            {"deck_id": fname, "title": title, "subtitle": sub, "theme_id": theme_id, "slides": slides},
            filename=fname,
        )
        assert Path(bundle["pptx"]["filepath"]).exists()
        assert Path(bundle["pdf"]["filepath"]).exists()
        assert Path(bundle["handout_pdf"]).exists()
        assert Path(bundle["docx"]["filepath"]).exists()
        assert Path(bundle["xlsx"]).exists()
        assert len(bundle["previews"]) >= 4
        assert all(Path(p).exists() for p in bundle["previews"])


def test_universe_api_endpoints():
    client = TestClient(app)
    assert client.get("/api/universe/stats").status_code == 200
    assert len(client.get("/api/universe/catalog?kind=themes&limit=50").json()) == 50
    r_match = client.post("/api/universe/match", json={"purpose": "Startup Pitch", "industry": "AI"})
    assert r_match.status_code == 200
    assert "recommended_theme" in r_match.json()


def test_visual_inspector_storyteller_coach_and_6d_score():
    from presentations.coach import generate_coaching_package
    from presentations.storyteller import build_story_deck
    from presentations.visual_inspector import inspect_pptx_visually

    # 1. AI Storytelling 10-beat deck (deterministic mode for fast unit test)
    story = build_story_deck(
        title="GridPulse AI",
        concept="Predictive transformer maintenance for Tier-2 utilities",
        purpose="Seed Investor Pitch",
        audience="DeepTech VCs",
        industry="Technology and AI",
        duration_minutes=10,
        use_llm=False,
    )
    assert len(story["slides"]) == 10
    assert len(story["narrative_beats"]) == 10

    # 2. Render & inspect visually
    res = render_themed_pptx(story, filename="test_story_visual")
    vis = inspect_pptx_visually(Path(res["filepath"]), deck_spec=story)
    assert vis["slide_count"] == 11
    assert vis["visual_score"] >= 80

    # 3. 6-dimension deterministic quality scoring
    dims = res["quality"]["dimensions"]
    for k in ("visual_quality", "narrative_quality", "evidence_quality", "financial_consistency", "audience_suitability", "presentation_readiness"):
        assert k in dims
        assert 0 <= dims[k] <= 100

    # 4. Presentation Coach
    coach = generate_coaching_package(story, duration_minutes=10, use_llm=False)
    assert coach["total_slides"] == 11
    assert len(coach["judge_qa"]) >= 3
    assert len(coach["potential_weaknesses"]) >= 3
    assert coach["rehearsal_mode"]["total_seconds"] > 0
