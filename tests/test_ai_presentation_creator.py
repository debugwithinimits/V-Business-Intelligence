"""Tests for the Offline AI Presentation Creator replacing old Pitch Desk."""
from fastapi.testclient import TestClient

from app.server import app
from presentations.ai_creator import select_design_identity, validate_and_repair_slides


def test_design_identity_differs_across_categories() -> None:
    d_pitch = select_design_identity({"title": "AI Startup Seed Deck", "category": "investor_pitch", "audience": "VCs"})
    d_acad = select_design_identity({"title": "Quantum Computing Lecture", "category": "academic_technical", "audience": "Engineering Students"})
    d_fin = select_design_identity({"title": "Q4 Financial Analysis", "category": "financial_analysis", "audience": "CFO & Board"})

    assert len({d_pitch["theme_id"], d_acad["theme_id"], d_fin["theme_id"]}) == 3
    assert len({d_pitch["bg_hex"], d_acad["bg_hex"], d_fin["bg_hex"]}) == 3


def test_validate_and_repair_slides_fixes_empty_and_long_bullets() -> None:
    brief = {"title": "Test Deck", "audience": "Executives"}
    slides = [
        {"slide_index": 1, "visual_type": "hero_cover", "title": "Test Deck", "bullets": [], "notes": ""},
        {"slide_index": 2, "visual_type": "two_column_cards", "title": "Empty Slide", "bullets": [], "notes": ""},
        {"slide_index": 3, "visual_type": "two_column_cards", "title": "Empty Slide", "bullets": ["A" * 160], "chart": {"categories": ["Q1"], "series": []}},
    ]
    repaired, qc = validate_and_repair_slides("Test prompt", brief, slides)
    assert qc["empty_slides"] == 0
    assert qc["repairs_count"] >= 4
    assert repaired[2]["title"] != repaired[1]["title"]
    assert len(repaired[2]["bullets"][0]) <= 130
    assert repaired[2]["chart"] is None


def test_ui_replaced_pitch_desk_with_ai_presentation_creator() -> None:
    client = TestClient(app)
    html = client.get("/").text
    assert "AI Presentation Creator" in html
    assert 'id="presPrompt"' in html
    assert 'id="presGenerateBtn"' in html
    # Ensure old manual Pitch Desk controls were removed
    assert 'id="pitchGenMode"' not in html
    assert 'id="universeThemeSelect"' not in html
    assert 'id="slideEditLayout"' not in html


def test_color_typography_style_and_memory(tmp_path) -> None:
    from presentations.color_intelligence import resolve_palette_from_description, contrast_ratio
    from presentations.typography import recommend_typography, discover_installed_fonts
    from presentations.style_intelligence import resolve_visual_style
    from presentations.version_history import snapshot_version, undo_version, redo_version

    pal = resolve_palette_from_description("dark navy with gold accents")
    assert pal["is_dark"] is True
    assert contrast_ratio(pal["text_hex"], pal["bg_hex"]) >= 4.5

    fonts = discover_installed_fonts()
    assert len(fonts) >= 5
    typo = recommend_typography("modern minimal")
    assert typo["title_font"]

    style = resolve_visual_style("Swiss minimalism")
    assert style["style_id"] == "swiss_minimal"

    # Version snapshot / undo / redo
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"v1")
    spec1 = {"title": "V1", "slides": [{"slide_index": 1, "title": "A"}]}
    snapshot_version(tmp_path, spec1, pptx, note="v1")
    pptx.write_bytes(b"v2")
    spec2 = {"title": "V2", "slides": [{"slide_index": 1, "title": "B"}]}
    snapshot_version(tmp_path, spec2, pptx, note="v2")

    u = undo_version(tmp_path, pptx)
    assert u["spec"]["title"] == "V1"
    assert pptx.read_bytes() == b"v1"
    r = redo_version(tmp_path, pptx)
    assert r["spec"]["title"] == "V2"
    assert pptx.read_bytes() == b"v2"


def test_template_library_internal_views_and_catalog() -> None:
    from presentations.template_library import TEMPLATE_CATEGORIES, list_templates
    from presentations.ai_creator import select_design_identity

    assert len(TEMPLATE_CATEGORIES) == 18
    items = list_templates()
    assert len(items) >= 15
    assert all(it["offline_available"] for it in items)

    # Selecting a template applies its OOXML palette/typography
    d = select_design_identity({"title": "Q1 Finance", "category": "financial_analysis", "audience": "CFO"}, template_id="ms_finance_1")
    assert d["template_id"] == "ms_finance_1"

    client = TestClient(app)
    html = client.get("/").text
    assert 'id="presCreateView"' in html
    assert 'id="presTemplatesView"' in html
    assert 'id="tplGalleryGrid"' in html

    r = client.get("/api/presentations/templates")
    assert r.status_code == 200
    assert len(r.json()["templates"]) >= 15


def test_airgap_design_systems_layouts_and_assets(tmp_path) -> None:
    from presentations.design_systems import DESIGN_SYSTEMS, select_context_aware_design_system
    from presentations.layout_catalog import LAYOUT_CATALOG
    from presentations.asset_library import asset_catalog_stats, save_local_svg_icon

    assert 30 <= len(DESIGN_SYSTEMS) <= 50
    assert len(LAYOUT_CATALOG) >= 100
    stats = asset_catalog_stats()
    assert stats["svg_icons"] >= 8
    assert stats["chart_styles"] >= 8
    assert stats["diagram_types"] >= 6

    svg = save_local_svg_icon(tmp_path, "growth", "#10B981")
    assert svg.exists() and "<svg" in svg.read_text()

    d1 = select_context_aware_design_system("AI Seed Pitch", "investor_pitch", "VCs", "Raise Seed", "medium", 10)
    d2 = select_context_aware_design_system("Quantum Lecture", "academic_technical", "Students", "Teach", "high", 8)
    assert d1["id"] != d2["id"]
