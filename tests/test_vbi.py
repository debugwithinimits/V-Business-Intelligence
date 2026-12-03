import json
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.server import app
from core.config import settings
from core.resource_manager import is_local_url, resource_manager
from document_processing.extractor import extract_document
from finance.engine import (
    FinancialInputs,
    compute_financial_model,
    export_financial_workbook,
    verify_financial_model,
)
from inference.ollama_client import OllamaClient, OllamaOfflineError, ollama_client
from nec.engine import load_practice_cases
from presentations.generator import create_docx, create_pptx, export_to_pdf
from retrieval.engine import retrieval_engine
from training.lab import create_starter_business_dataset


def test_offline_url_guard():
    assert is_local_url("http://127.0.0.1:11434") is True
    assert is_local_url("http://localhost:11434") is True
    assert is_local_url("https://api.openai.com") is False
    with pytest.raises(OllamaOfflineError):
        OllamaClient(base_url="https://api.openai.com")


def test_resource_manager_stats():
    stats = resource_manager.get_system_stats()
    assert stats["ram_total_gb"] > 0
    assert stats["disk_free_gb"] > 0
    ok, _ = resource_manager.check_can_run(required_free_gb=0.5)
    assert ok is True


def test_financial_calculations_and_excel_formulas():
    inp = FinancialInputs(
        business_name="TestVenture",
        months=12,
        initial_cash=300000,
        starting_customers=40,
        monthly_new_customers=20,
        monthly_churn_rate=0.05,
        price_per_unit=1500,
        variable_cost_per_unit=300,
        fixed_monthly_opex=80000,
        monthly_marketing_spend=20000,
    )
    model = compute_financial_model(inp)
    ver = verify_financial_model(model)
    assert ver["verified"] is True
    assert model["summary"]["gross_margin_pct"] == 80.0
    assert model["summary"]["cac"] == 1000.0
    assert model["summary"]["ltv_cac_ratio"] > 1.0

    xlsx_path = export_financial_workbook(model, filename="test_fin_model")
    assert xlsx_path.exists() and xlsx_path.stat().st_size > 0
    wb = openpyxl.load_workbook(xlsx_path, data_only=False)
    assert "Monthly P&L & Cash Flow" in wb.sheetnames
    ws = wb["Monthly P&L & Cash Flow"]
    assert str(ws["C2"].value).startswith("=")


def test_pptx_and_docx_generation_and_pdf_export():
    res = create_pptx(
        title="Test Pitch Deck",
        subtitle="Automated Validation",
        slides_spec=[
            {"title": "Problem", "bullets": ["Point A", "Point B"]},
            {"title": "Growth", "bullets": ["Strong traction"], "chart": {"title": "Rev", "labels": ["Q1", "Q2"], "values": [10, 25]}},
        ],
        filename="test_deck",
    )
    assert res["validated"] is True
    assert res["slide_count"] == 3
    assert Path(res["filepath"]).exists()

    docx_res = create_docx(
        title="Test Business Plan",
        sections=[{"heading": "Summary", "body": "Executive summary text", "bullets": ["Item 1"]}],
        filename="test_plan",
    )
    assert docx_res["validated"] is True

    # Test PDF export if LibreOffice is installed
    try:
        pdf_res = export_to_pdf(Path(res["filepath"]))
        assert pdf_res["validated"] is True
        assert Path(pdf_res["filepath"]).read_bytes()[:5] == b"%PDF-"
    except RuntimeError:
        pytest.skip("LibreOffice not yet available for PDF test")


def test_knowledge_indexing_and_hybrid_search():
    res = retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)
    assert retrieval_engine.stats()["total_documents"] >= 9
    hits = retrieval_engine.search("LTV:CAC ratio and payback period", top_k=4)
    assert len(hits) > 0
    assert any("finance" in h["filename"].lower() for h in hits)

    # Duplicate detection check
    sample_file = settings.KNOWLEDGE_LIBRARY_DIR / "01_entrepreneurship_and_startups.md"
    dup = retrieval_engine.index_file(sample_file)
    assert dup["status"] == "duplicate"


def test_nec_cases_count():
    cases = load_practice_cases()
    assert len(cases) >= 20


def test_training_dataset_prep():
    res = create_starter_business_dataset()
    assert res["train_count"] >= 7
    assert Path(res["train_path"]).exists()
    assert Path(res["valid_path"]).exists()


def test_ocr_and_multiformat_extraction(tmp_path: Path):
    import fitz
    from PIL import Image, ImageDraw

    # 1. Create a scanned-style image-only PDF to trigger Tesseract OCR
    img = Image.new("RGB", (800, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 80), "NEC IIT BOMBAY STARTUP TEST 2026", fill="black")
    img_path = tmp_path / "scan.png"
    img.save(img_path)

    pdf_path = tmp_path / "scanned_doc.pdf"
    doc = fitz.open()
    page = doc.new_page(width=800, height=200)
    page.insert_image(fitz.Rect(0, 0, 800, 200), filename=str(img_path))
    doc.save(pdf_path)
    doc.close()

    extracted = extract_document(pdf_path)
    assert extracted.ocr_used is True
    assert len(extracted.pages) == 1
    assert "NEC" in extracted.pages[0].text.upper()

    # 2. CSV extraction
    csv_path = tmp_path / "sample.csv"
    csv_path.write_text("startup,revenue\nAlpha,50000\nBeta,120000\n", encoding="utf-8")
    csv_ext = extract_document(csv_path)
    assert "Alpha" in csv_ext.pages[0].text


def test_fastapi_endpoints():
    client = TestClient(app)
    r = client.get("/api/status")
    assert r.status_code == 200
    data = r.json()
    assert data["offline_mode"] is True

    r_cases = client.get("/api/nec/cases")
    assert r_cases.status_code == 200
    assert len(r_cases.json()) >= 20


def test_nec_staged_workflow_and_11_slide_export():
    from nec.workflow import create_workflow, export_workflow_deliverables, get_workflow, run_stage, update_and_approve_stage

    wf = create_workflow(
        title="Test Staged Venture",
        mode="case_solver",
        prompt_text="Build a campus textbook rental platform.",
    )
    wf_id = wf["id"]
    assert wf["current_stage"] == 1

    # Approve Stage 1 & 2 edits
    update_and_approve_stage(wf_id, 1, {"problem_understanding": "High textbook cost", "underlying_issue": "Single-semester use", "stakeholders": ["Students"]}, approve=True)
    update_and_approve_stage(wf_id, 2, {"selected_solution": "Deposit-backed P2P rental", "selection_rationale": "Zero inventory"}, approve=True)

    # Run Stage 3 (deterministic finance) and Stage 4 (11-slide draft)
    wf3 = run_stage(wf_id, 3, model="qwen3:4b")
    assert "financial_outcomes" in wf3["stages"]["3"]
    assert wf3["stages"]["3"]["financial_outcomes"]["total_revenue"] > 0

    wf4 = run_stage(wf_id, 4, model="qwen3:4b")
    assert len(wf4["slides"]) == 11

    # Explicit export
    exp = export_workflow_deliverables(wf_id)
    assert exp["pptx"]["slide_count"] == 12  # 1 cover + 11 content slides
    assert Path(exp["pptx"]["filepath"]).exists()
    assert Path(exp["xlsx_path"]).exists()
    assert Path(exp["pdf"]["filepath"]).exists()


def test_websocket_origin_validation_and_cache_headers():
    from starlette.websockets import WebSocketDisconnect

    client = TestClient(app)

    # 1. No-cache headers on UI & static assets
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "no-store" in r_home.headers.get("cache-control", "")
    assert "serviceWorker" in r_home.text

    r_js = client.get("/static/app.js")
    assert r_js.status_code == 200
    assert "no-store" in r_js.headers.get("cache-control", "")

    # 2. Localhost WebSocket origin accepted
    with client.websocket_connect("/ws", headers={"origin": "http://127.0.0.1:8000"}) as ws:
        msg = ws.receive_json()
        assert msg["type"] == "status"
        assert msg["offline_mode"] is True
        ws.send_text("ping")
        ack = ws.receive_json()
        assert ack["echo"] == "ping"

    # 3. External WebSocket origin rejected
    with pytest.raises((WebSocketDisconnect, Exception)):
        with client.websocket_connect("/ws", headers={"origin": "https://evil.example.com"}) as ws:
            ws.receive_json()


def test_airllm_compatibility_and_ollama_fallback(tmp_path: Path):
    from inference.airllm_adapter import AirLLMAdapter, airllm_adapter
    from inference.engine_router import InferenceRouter

    # 1. Missing isolated venv -> unavailable
    missing_adapter = AirLLMAdapter(venv_python=tmp_path / "no_python")
    assert missing_adapter.is_available() is False

    # 2. Unsupported architecture on macOS (e.g., Qwen3ForCausalLM)
    qwen_dir = tmp_path / "qwen3_local"
    qwen_dir.mkdir()
    (qwen_dir / "config.json").write_text(json.dumps({"architectures": ["Qwen3ForCausalLM"]}), encoding="utf-8")
    ok, reason = airllm_adapter.check_model_compatibility(str(qwen_dir))
    assert ok is False
    assert "not supported" in reason.lower()

    # 3. Supported architecture on macOS (LlamaForCausalLM) passes compatibility check
    llama_dir = tmp_path / "llama_local"
    llama_dir.mkdir()
    (llama_dir / "config.json").write_text(json.dumps({"architectures": ["LlamaForCausalLM"]}), encoding="utf-8")
    ok_llama, _ = airllm_adapter.check_model_compatibility(str(llama_dir))
    assert ok_llama is True

    # 4. Offline remote model blocked
    ok_remote, reason_remote = airllm_adapter.check_model_compatibility("meta-llama/Meta-Llama-3-8B")
    assert ok_remote is False
    assert "offline" in reason_remote.lower()

    # 5. Router lists Ollama as default & falls back gracefully from AirLLM to Ollama
    router = InferenceRouter(airllm=missing_adapter)
    backends = router.list_backends()
    assert backends["default"] == "ollama"

    res = router.generate(prompt="Say OK in one word.", backend="airllm", model=str(qwen_dir))
    assert res["backend"] == "ollama"
    assert res["fallback_used"] is True
    assert "unavailable" in res["fallback_reason"].lower()

    # 6. /api/backends endpoint
    client = TestClient(app)
    r = client.get("/api/backends")
    assert r.status_code == 200
    assert r.json()["default"] == "ollama"
