"""Tests for Pitch Desk Microsoft PowerPoint MCP integration, no-silent-fallback, and fallback mode."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from app.server import app
from presentations.ppt_mcp_client import (
    PowerPointMCPError,
    find_powerpoint_app,
    generate_pitch_desk,
    probe_ppt_mcp_status,
)


def test_ppt_mcp_probe_and_no_silent_fallback():
    status = probe_ppt_mcp_status()
    assert status["mcp_installed"] is True
    assert status["mcp_connected"] is True
    assert status["mcp_tools_count"] >= 1

    deck = {
        "title": "CampusCycle — 5-Slide Pitch",
        "subtitle": "Circular Campus E-Waste",
        "theme_id": "solar_canopy",
        "slides": [
            {"title": "Problem", "bullets": ["Unstructured campus e-waste"], "notes": "Speaker note 1"},
            {"title": "Solution", "bullets": ["Refurbish & Student Lease"], "notes": "Speaker note 2"},
            {"title": "Unit Economics", "bullets": ["GM: 79% | LTV:CAC 16.5x"], "chart": {"title": "3-Yr Scenarios (INR Lakhs)", "unit": "INR Lakhs", "labels": ["Cons", "Base", "Opt"], "values": [60, 87, 120]}, "notes": "Speaker note 3"},
            {"title": "Ask & Roadmap", "bullets": ["INR 5L Seed -> 3-Campus Pilot"], "notes": "Speaker note 4"},
        ],
    }

    if find_powerpoint_app() is None:
        # Must NOT silently fall back to python-pptx when powerpoint_mcp is requested
        with pytest.raises(PowerPointMCPError):
            generate_pitch_desk(deck, mode="powerpoint_mcp", filename="should_not_exist")

    # Explicit fallback mode generates 5-slide editable PPTX + PDF (1 cover + 4 content = 5 slides)
    res = generate_pitch_desk(deck, mode="python_pptx", filename="campuscycle_ppt_mcp_fallback_5slides")
    assert res["engine"] == "python_pptx"
    assert res["slide_count"] == 5
    assert Path(res["filepath"]).exists()
    assert Path(res["pdf_filepath"]).exists()

    prs = Presentation(res["filepath"])
    assert len(prs.slides) == 5
    assert any(shp.has_chart for shp in prs.slides[3].shapes)
    assert "Speaker note 1" in prs.slides[1].notes_slide.notes_text_frame.text


def test_ppt_mcp_api_endpoints():
    client = TestClient(app)
    r = client.get("/api/pitch/ppt-mcp/status")
    assert r.status_code == 200
    assert r.json()["mcp_connected"] is True

    # Explicit fallback mode generates PPTX + PDF and returns working download URLs
    r_gen = client.post(
        "/api/pitch/generate-with-mode",
        json={
            "deck_spec": {
                "title": "Download Workflow Test",
                "slides": [{"title": "Slide 1", "bullets": ["Point A"]}],
            },
            "mode": "python_pptx",
            "filename": "test_download_workflow",
        },
    )
    assert r_gen.status_code == 200
    body = r_gen.json()
    assert body["engine"] == "python_pptx"
    assert body["download_url"].startswith("/api/outputs/download?path=")
    assert body["pdf_download_url"].startswith("/api/outputs/download?path=")

    # Download PPTX & PDF using returned URLs
    dl_pptx = client.get(body["download_url"])
    assert dl_pptx.status_code == 200 and len(dl_pptx.content) > 1000
    dl_pdf = client.get(body["pdf_download_url"])
    assert dl_pdf.status_code == 200 and dl_pdf.content[:5] == b"%PDF-"

    # Relative path & security traversal checks
    assert client.get("/api/outputs/download?path=test_download_workflow.pptx").status_code == 200
    assert client.get("/api/outputs/download?path=outputs/test_download_workflow.pptx").status_code == 200
    assert client.get("/api/outputs/download?path=nonexistent_file.pptx").status_code == 404
    assert client.get("/api/outputs/download?path=../core/config.py").status_code == 404

    # PowerPoint MCP route never silently falls back to python-pptx
    r_mcp = client.post(
        "/api/pitch/generate-with-mode",
        json={"deck_spec": {"title": "Test", "slides": [{"title": "S1", "bullets": ["B1"]}]}, "mode": "powerpoint_mcp"},
    )
    if r_mcp.status_code == 200:
        assert r_mcp.json()["engine"] == "powerpoint_mcp"
    else:
        assert r_mcp.status_code == 503
