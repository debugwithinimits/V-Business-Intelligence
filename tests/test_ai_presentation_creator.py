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
