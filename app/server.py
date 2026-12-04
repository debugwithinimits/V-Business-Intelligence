import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from urllib.parse import urlparse

from agents.decision_matrix import campuscycle_five_strategies, compare_strategies
from agents.startup_lab import STARTUP_MODULES, run_startup_lab
from core.config import settings
from core.database import db
from core.resource_manager import apply_offline_environment, resource_manager
from finance.engine import (
    FinancialInputs,
    compute_financial_model,
    export_financial_workbook,
    verify_financial_model,
)
from finance.reality_checks import build_assumption_register, run_reality_checks
from finance.reality_engine import (
    RealityFinancialInputs,
    compute_reality_model,
    export_reality_workbook,
    run_four_scenarios,
    run_sensitivity_analysis,
)
from inference.engine_router import inference_router
from inference.ollama_client import OllamaOfflineError, ollama_client
from nec.engine import load_practice_cases, solve_nec_challenge
from nec.command_center import (
    ARENA_FORMATS,
    RESTRICTION_MODES,
    ROLES_CATALOG,
    allocate_and_rotate_roles,
    evaluate_submission_with_judge,
    generate_surprise_twist,
    get_performance_dashboard,
    get_persisted_rotation_step,
    ingest_nec_knowledge,
    run_ecell_operations_plan,
    run_finals_simulation,
    seed_team_roster,
)
from nec.storage import list_attempts, list_finals_runs, list_members, list_vault_entries, upsert_member
from nec.workflow import (
    create_workflow,
    export_workflow_deliverables,
    get_workflow,
    list_workflows,
    run_stage,
    update_and_approve_stage,
)
from presentations.generator import create_docx, create_pptx, export_to_pdf
from presentations.coach import generate_coaching_package
from presentations.ingestion import LicenseRejectionError, ingest_template_asset, list_ingested_assets
from presentations.matcher import recommend_theme
from presentations.ai_creator import create_presentation_from_prompt, retry_presentation_from_saved_spec
from presentations.color_intelligence import list_palette_presets
from presentations.editor import apply_conversational_edit
from presentations.memory import list_design_presets, save_design_preset
from presentations.ppt_mcp_client import (
    PowerPointMCPError,
    generate_pitch_desk,
    open_in_powerpoint,
    ppt_mcp_manager,
    probe_ppt_mcp_status,
)
from presentations.style_intelligence import list_visual_styles
from presentations.template_library import (
    TEMPLATE_CATEGORIES,
    get_template,
    import_user_template,
    list_templates,
)
from presentations.typography import list_typography_presets
from presentations.quality_checker import audit_presentation
from presentations.slide_engine import (
    export_full_presentation_bundle,
    list_deck_versions,
    render_themed_pptx,
    save_deck_version,
)
from presentations.storyteller import build_story_deck
from presentations.template_universe import CATEGORIES, search_catalog, universe_stats
from presentations.visual_inspector import inspect_pptx_visually
from research.engine import run_deep_research
from retrieval.engine import retrieval_engine
from training.lab import (
    create_starter_business_dataset,
    list_adapters,
    prepare_instruction_dataset,
    run_lora_training,
)

apply_offline_environment()

app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION)

static_dir = settings.BASE_DIR / "ui" / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.middleware("http")
async def no_cache_ui_middleware(request: Request, call_next):
    """Prevent stale browser caching of HTML/JS/CSS on localhost:8000."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


def _is_allowed_ws_origin(origin: Optional[str]) -> bool:
    if not origin:
        return True
    parsed = urlparse(origin)
    return parsed.hostname in ("127.0.0.1", "localhost", "::1")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    if not _is_allowed_ws_origin(origin):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    await websocket.send_json({"type": "status", "app": settings.APP_NAME, "offline_mode": settings.OFFLINE_MODE})
    try:
        while True:
            msg = await websocket.receive_text()
            await websocket.send_json({"type": "ack", "echo": msg[:200]})
    except WebSocketDisconnect:
        pass


# --- Request Models ---
class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    model: Optional[str] = None
    use_rag: bool = True


class ResearchRequest(BaseModel):
    question: str
    model: Optional[str] = None
    export_docx: bool = False


class StartupLabRequest(BaseModel):
    startup_name: str
    idea_description: str
    module_type: str
    target_market: str = "India"
    model: Optional[str] = None


class FinanceRequest(BaseModel):
    business_name: str = "Venture Alpha"
    currency: str = "INR"
    months: int = 12
    initial_cash: float = 500000.0
    starting_customers: int = 50
    monthly_new_customers: int = 25
    monthly_churn_rate: float = 0.04
    price_per_unit: float = 2000.0
    variable_cost_per_unit: float = 500.0
    fixed_monthly_opex: float = 120000.0
    monthly_marketing_spend: float = 40000.0
    tax_rate: float = 0.25
    export_xlsx: bool = True


class PitchRequest(BaseModel):
    title: str
    subtitle: str = "Executive Presentation"
    deck_type: str = "pitch_deck"
    slides: List[Dict[str, Any]]
    export_pdf: bool = False


class DocxRequest(BaseModel):
    title: str
    sections: List[Dict[str, Any]]
    export_pdf: bool = False


class NecSolveRequest(BaseModel):
    prompt_text: str = ""
    mode: str = "case_solver"
    case_id: Optional[str] = None
    case_title: Optional[str] = None
    duration_minutes: int = 30
    model: Optional[str] = None
    generate_exports: bool = True


class SearchRequest(BaseModel):
    query: str
    top_k: int = 6
    category: Optional[str] = None


class BenchmarkRequest(BaseModel):
    model: str
    num_ctx: int = 8192


class TrainingRunRequest(BaseModel):
    dataset_name: str = "starter_business"
    iters: int = 20
    lora_layers: int = 4


class SettingUpdateRequest(BaseModel):
    key: str
    value: Any


# --- Startup & Shutdown Hooks ---
@app.on_event("startup")
def on_startup() -> None:
    if retrieval_engine.stats()["total_documents"] == 0:
        retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)
    # Auto-start local Ollama if installed and not already running
    if not ollama_client.is_healthy():
        ollama_bin = shutil.which("ollama")
        if ollama_bin:
            import subprocess
            import time

            subprocess.Popen(
                [ollama_bin, "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            for _ in range(15):
                if ollama_client.is_healthy():
                    break
                time.sleep(1)
    # Start single persistent PowerPoint MCP subprocess & stdio session
    ppt_mcp_manager.ensure_started()


@app.on_event("shutdown")
def on_shutdown() -> None:
    ppt_mcp_manager.stop()


# --- UI Entry ---
@app.get("/", response_class=HTMLResponse)
def serve_ui() -> HTMLResponse:
    index_file = settings.BASE_DIR / "ui" / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>V Business Intelligence UI not found</h1>", status_code=404)
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


# --- System & Status ---
@app.get("/api/status")
def get_status() -> Dict[str, Any]:
    ollama_ok = ollama_client.is_healthy()
    models = ollama_client.list_models() if ollama_ok else []
    running = ollama_client.get_running_models() if ollama_ok else []
    installed_names = [m.get("name") for m in models]
    qwen8b_ok = any((n or "").startswith("qwen3:8b") for n in installed_names)
    active_model = db.get_setting("active_model", settings.DEFAULT_MODEL)
    ppt_status = probe_ppt_mcp_status()
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "offline_mode": settings.OFFLINE_MODE,
        "ollama_healthy": ollama_ok,
        "qwen3_8b_available": qwen8b_ok,
        "active_model": active_model,
        "installed_models": installed_names,
        "running_models": [m.get("name") for m in running],
        "powerpoint": ppt_status,
        "system": resource_manager.get_system_stats(),
        "knowledge": retrieval_engine.stats(),
        "generated_files_count": len(db.list_generated_files(limit=100)),
    }


@app.get("/api/backends")
def list_backends() -> Dict[str, Any]:
    return inference_router.list_backends()


@app.post("/api/models/unload")
def unload_models() -> Dict[str, Any]:
    ollama_client.unload_all_models()
    return {"status": "unloaded", "running_models": ollama_client.get_running_models()}


@app.post("/api/models/benchmark")
def benchmark_model(req: BenchmarkRequest) -> Dict[str, Any]:
    try:
        return ollama_client.benchmark_model(model=req.model, num_ctx=req.num_ctx)
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/api/settings")
def update_setting(req: SettingUpdateRequest) -> Dict[str, Any]:
    db.set_setting(req.key, req.value)
    return {"status": "saved", "key": req.key, "value": req.value}


# --- Ask V (Chat + Local RAG) ---
@app.post("/api/ask")
def ask_v(req: ChatRequest) -> Dict[str, Any]:
    conv_id = req.conversation_id or str(uuid.uuid4())
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)

    citations = []
    context_block = ""
    if req.use_rag:
        hits = retrieval_engine.search(req.message, top_k=5)
        citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
        if hits:
            context_block = "\n\n".join(
                f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits
            )

    history = db.get_messages(conv_id)[-6:]
    messages = [
        {
            "role": "system",
            "content": (
                "You are V Business Intelligence, an offline-first specialist business, startup, finance, "
                "and NEC competition analyst. Cite local sources as [filename, p.X] when provided. "
                "Never claim live internet access."
            ),
        }
    ]
    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})

    user_content = req.message
    if context_block:
        user_content = f"Local Knowledge Context:\n{context_block}\n\nUser Question: {req.message}"
    messages.append({"role": "user", "content": user_content})

    try:
        res = ollama_client.chat(messages=messages, model=model, num_ctx=settings.DEFAULT_NUM_CTX)
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    db.save_message(conv_id, req.message[:60], model, "user", req.message)
    db.save_message(conv_id, req.message[:60], model, "assistant", res["message"], citations)

    return {
        "conversation_id": conv_id,
        "model": model,
        "reply": res["message"],
        "citations": citations,
        "tokens_per_sec": res["tokens_per_sec"],
    }


@app.get("/api/conversations")
def list_conversations() -> List[Dict[str, Any]]:
    return db.list_conversations()


# --- Deep Research ---
@app.post("/api/research")
def deep_research(req: ResearchRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return run_deep_research(question=req.question, model=model, export_docx=req.export_docx)
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/research/history")
def research_history() -> List[Dict[str, Any]]:
    return db.list_research_reports()


# --- Startup Lab ---
@app.get("/api/startup/modules")
def startup_modules() -> Dict[str, str]:
    return STARTUP_MODULES


@app.post("/api/startup/run")
def startup_run(req: StartupLabRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return run_startup_lab(
            startup_name=req.startup_name,
            idea_description=req.idea_description,
            module_type=req.module_type,
            target_market=req.target_market,
            model=model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


# --- Financial Studio ---
@app.post("/api/finance/model")
def run_finance(req: FinanceRequest) -> Dict[str, Any]:
    inp = FinancialInputs(
        business_name=req.business_name,
        currency=req.currency,
        months=req.months,
        initial_cash=req.initial_cash,
        starting_customers=req.starting_customers,
        monthly_new_customers=req.monthly_new_customers,
        monthly_churn_rate=req.monthly_churn_rate,
        price_per_unit=req.price_per_unit,
        variable_cost_per_unit=req.variable_cost_per_unit,
        fixed_monthly_opex=req.fixed_monthly_opex,
        monthly_marketing_spend=req.monthly_marketing_spend,
        tax_rate=req.tax_rate,
    )
    model = compute_financial_model(inp)
    verification = verify_financial_model(model)
    xlsx_path = str(export_financial_workbook(model)) if req.export_xlsx else None
    return {
        "model": model,
        "verification": verification,
        "xlsx_path": xlsx_path,
    }


@app.post("/api/finance/reality-model")
def run_reality_finance(payload: Dict[str, Any]) -> Dict[str, Any]:
    export_xlsx = bool(payload.pop("export_xlsx", True))
    valid_fields = {k: v for k, v in payload.items() if k in RealityFinancialInputs.__dataclass_fields__}
    inp = RealityFinancialInputs(**valid_fields)
    model = compute_reality_model(inp)
    scenarios = run_four_scenarios(inp)
    sensitivity = run_sensitivity_analysis(inp)
    checks = run_reality_checks(model)
    assumptions = build_assumption_register(inp)
    xlsx_path = str(export_reality_workbook(model, scenarios, sensitivity)) if export_xlsx else None
    return {
        "model": model,
        "scenarios": scenarios,
        "sensitivity": sensitivity,
        "reality_checks": checks,
        "assumption_register": assumptions,
        "xlsx_path": xlsx_path,
    }


@app.post("/api/strategy/decision-matrix")
def run_decision_matrix(payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if payload and payload.get("strategies"):
        return compare_strategies(payload["strategies"], weights=payload.get("weights"))
    return campuscycle_five_strategies()


# --- Pitch Studio ---
@app.post("/api/pitch/pptx")
def build_pptx(req: PitchRequest) -> Dict[str, Any]:
    res = create_pptx(
        title=req.title,
        subtitle=req.subtitle,
        slides_spec=req.slides,
        deck_type=req.deck_type,
    )
    if req.export_pdf:
        try:
            pdf_res = export_to_pdf(Path(res["filepath"]))
            res["pdf_filepath"] = pdf_res["filepath"]
        except Exception as exc:
            res["pdf_error"] = str(exc)
    return res


@app.post("/api/pitch/docx")
def build_docx(req: DocxRequest) -> Dict[str, Any]:
    res = create_docx(title=req.title, sections=req.sections)
    if req.export_pdf:
        try:
            pdf_res = export_to_pdf(Path(res["filepath"]))
            res["pdf_filepath"] = pdf_res["filepath"]
        except Exception as exc:
            res["pdf_error"] = str(exc)
    return res


# --- Presentation Universe (Template Intelligence & Editor) ---
class MatchRequest(BaseModel):
    purpose: str = ""
    audience: str = ""
    industry: str = ""
    context: str = ""
    formality: str = ""
    duration_minutes: int = 15
    content_density: str = "medium"
    visual_identity: str = ""


class UniverseDeckRequest(BaseModel):
    deck_id: Optional[str] = None
    title: str
    subtitle: str = "Executive Presentation"
    theme_id: str = "obsidian_emerald"
    theme_overrides: Optional[Dict[str, str]] = None
    density: str = "medium"
    logo_path: Optional[str] = None
    slides: List[Dict[str, Any]]
    finance_inputs: Optional[Dict[str, Any]] = None


class RegenerateSlideRequest(BaseModel):
    deck_title: str
    slide_title: str
    instruction: str = "Make it sharper, concise, and quantified."
    current_bullets: List[str] = []


class VersionSaveRequest(BaseModel):
    deck_spec: Dict[str, Any]
    note: str = "Saved version"


@app.get("/api/universe/stats")
def api_universe_stats() -> Dict[str, Any]:
    return {"stats": universe_stats(), "categories": CATEGORIES}


@app.get("/api/universe/catalog")
def api_universe_catalog(kind: str = "themes", category: Optional[str] = None, q: str = "", limit: int = 60) -> List[Dict[str, Any]]:
    try:
        return search_catalog(query=q, category=category, kind=kind, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/universe/match")
def api_universe_match(req: MatchRequest) -> Dict[str, Any]:
    return recommend_theme(**req.model_dump())


@app.post("/api/universe/render")
def api_universe_render(req: UniverseDeckRequest) -> Dict[str, Any]:
    return render_themed_pptx(req.model_dump())


@app.post("/api/universe/export-bundle")
def api_universe_export_bundle(req: UniverseDeckRequest) -> Dict[str, Any]:
    return export_full_presentation_bundle(req.model_dump(), finance_inputs=req.finance_inputs)


@app.post("/api/universe/audit")
def api_universe_audit(req: UniverseDeckRequest) -> Dict[str, Any]:
    return audit_presentation(deck_spec=req.model_dump())


@app.post("/api/universe/regenerate-slide")
def api_universe_regen_slide(req: RegenerateSlideRequest) -> Dict[str, Any]:
    prompt = (
        f"Presentation: {req.deck_title}\nSlide: {req.slide_title}\n"
        f"Current bullets: {req.current_bullets}\nInstruction: {req.instruction}\n"
        "Return ONLY JSON: {\"title\": \"...\", \"bullets\": [\"...\", \"...\"], \"notes\": \"...\"}"
    )
    res = ollama_client.generate(prompt=prompt, json_mode=True, temperature=0.35)
    try:
        import json
        return json.loads(res["response"])
    except Exception:
        return {"title": req.slide_title, "bullets": req.current_bullets or [res["response"][:200]], "notes": ""}


@app.post("/api/universe/logo")
async def api_universe_logo(file: UploadFile = File(...)) -> Dict[str, Any]:
    logos_dir = settings.BASE_DIR / "assets" / "logos"
    logos_dir.mkdir(parents=True, exist_ok=True)
    dest = logos_dir / Path(file.filename or "logo.png").name
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"logo_path": str(dest)}


@app.post("/api/universe/ingest")
async def api_universe_ingest(
    file: UploadFile = File(...),
    title: str = Form(...),
    source: str = Form("User Upload"),
    url: str = Form(""),
    author: str = Form("User"),
    license_name: str = Form("USER-OWNED"),
    attribution: str = Form(""),
    allows_modification: bool = Form(True),
    allows_redistribution: bool = Form(True),
    allows_commercial: bool = Form(True),
    user_owned: bool = Form(True),
) -> Dict[str, Any]:
    tmp_dir = settings.BASE_DIR / "presentations" / "user_templates" / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / Path(file.filename or "template.json").name
    with open(tmp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        return ingest_template_asset(
            filepath=tmp_path,
            title=title,
            source=source,
            url=url,
            author=author,
            license_name=license_name,
            attribution=attribution,
            allows_modification=allows_modification,
            allows_redistribution=allows_redistribution,
            allows_commercial=allows_commercial,
            is_bundled=False,
            user_owned=user_owned,
        )
    except LicenseRejectionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        tmp_path.unlink(missing_ok=True)


@app.get("/api/universe/ingested")
def api_universe_ingested() -> List[Dict[str, Any]]:
    return list_ingested_assets()


@app.post("/api/universe/versions/{deck_id}")
def api_save_version(deck_id: str, req: VersionSaveRequest) -> Dict[str, Any]:
    return save_deck_version(deck_id, req.deck_spec, note=req.note)


@app.get("/api/universe/versions/{deck_id}")
def api_list_versions(deck_id: str) -> List[Dict[str, Any]]:
    return list_deck_versions(deck_id)


class StoryRequest(BaseModel):
    title: str
    concept: str
    purpose: str = "Investor Pitch"
    audience: str = "Seed Investors"
    industry: str = "Technology"
    context: str = "Startup Pitch"
    duration_minutes: int = 10
    finance_inputs: Optional[Dict[str, Any]] = None
    use_llm: bool = True


class CoachRequest(BaseModel):
    deck_spec: Dict[str, Any]
    duration_minutes: int = 10
    audience: str = "Competition Judges & Seed Investors"
    use_llm: bool = True


@app.post("/api/universe/story")
def api_universe_story(req: StoryRequest) -> Dict[str, Any]:
    return build_story_deck(**req.model_dump())


@app.post("/api/universe/coach")
def api_universe_coach(req: CoachRequest) -> Dict[str, Any]:
    return generate_coaching_package(**req.model_dump())


@app.post("/api/universe/visual-inspect")
def api_universe_visual_inspect(req: UniverseDeckRequest) -> Dict[str, Any]:
    res = render_themed_pptx(req.model_dump())
    return inspect_pptx_visually(Path(res["filepath"]), deck_spec=req.model_dump())


# --- Pitch Desk Microsoft PowerPoint MCP ---
class PitchGenerateModeRequest(BaseModel):
    deck_spec: Dict[str, Any]
    mode: str = "powerpoint_mcp"  # "powerpoint_mcp" | "python_pptx"
    filename: Optional[str] = None


@app.get("/api/pitch/ppt-mcp/status")
def api_ppt_mcp_status() -> Dict[str, Any]:
    return probe_ppt_mcp_status()


@app.post("/api/pitch/generate-with-mode")
def api_pitch_generate_with_mode(req: PitchGenerateModeRequest) -> Dict[str, Any]:
    try:
        return generate_pitch_desk(req.deck_spec, mode=req.mode, filename=req.filename)
    except PowerPointMCPError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Offline AI Presentation Creator (Replaces Old Pitch Desk) ---
class AICreatePresentationRequest(BaseModel):
    prompt: str
    render_engine: str = "powerpoint_mcp"
    use_vault: bool = True
    template_id: Optional[str] = None


class AIRetryPresentationRequest(BaseModel):
    spec_path: str
    render_engine: str = "powerpoint_mcp"


class OpenPowerPointRequest(BaseModel):
    filepath: str


class ConversationalEditRequest(BaseModel):
    spec_path: str
    instruction: str = ""
    palette_desc: Optional[str] = None
    typography_desc: Optional[str] = None
    style_desc: Optional[str] = None


class SavePresetRequest(BaseModel):
    name: str
    design: Dict[str, Any]


@app.get("/api/presentations/templates")
def api_presentations_templates(
    category: str = "All Templates",
    q: str = "",
    sort_by: str = "name",
    offline_only: bool = False,
) -> Dict[str, Any]:
    return {
        "categories": TEMPLATE_CATEGORIES,
        "templates": list_templates(category=category, q=q, sort_by=sort_by, offline_only=offline_only),
    }


@app.get("/api/presentations/template-thumb/{template_id}")
def api_presentations_template_thumb(template_id: str) -> FileResponse:
    tpl = get_template(template_id)
    if not tpl or not tpl.get("thumbnail_path") or not Path(tpl["thumbnail_path"]).is_file():
        raise HTTPException(status_code=404, detail="Template thumbnail not found")
    return FileResponse(tpl["thumbnail_path"], media_type="image/png")


@app.post("/api/presentations/templates/upload")
async def api_presentations_upload_template(file: UploadFile = File(...)) -> Dict[str, Any]:
    try:
        raw = await file.read()
        return import_user_template(file.filename or "template.pptx", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/presentations/edit")
def api_presentations_edit(req: ConversationalEditRequest) -> Any:
    try:
        return apply_conversational_edit(
            spec_path=req.spec_path,
            instruction=req.instruction,
            palette_desc=req.palette_desc,
            typography_desc=req.typography_desc,
            style_desc=req.style_desc,
        )
    except PowerPointMCPError as exc:
        return JSONResponse(status_code=503, content={"detail": str(exc), "spec_path": req.spec_path})
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/presentations/design-options")
def api_presentations_design_options() -> Dict[str, Any]:
    return {
        "palettes": list_palette_presets(),
        "typography": list_typography_presets(),
        "styles": list_visual_styles(),
        "saved_presets": list_design_presets(),
    }


@app.post("/api/presentations/presets")
def api_presentations_save_preset(req: SavePresetRequest) -> Dict[str, Any]:
    try:
        return save_design_preset(req.name, req.design)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/presentations/create")
def api_presentations_create(req: AICreatePresentationRequest) -> Any:
    try:
        return create_presentation_from_prompt(
            prompt=req.prompt,
            render_engine=req.render_engine,
            use_vault=req.use_vault,
            template_id=req.template_id,
        )
    except PowerPointMCPError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "detail": str(exc),
                "spec_path": getattr(exc, "spec_path", None),
                "run_dir": getattr(exc, "run_dir", None),
                "report_download_url": getattr(exc, "report_download_url", None),
                "can_retry": bool(getattr(exc, "spec_path", None)),
            },
        )
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/presentations/retry")
def api_presentations_retry(req: AIRetryPresentationRequest) -> Any:
    try:
        return retry_presentation_from_saved_spec(req.spec_path, render_engine=req.render_engine)
    except PowerPointMCPError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "detail": str(exc),
                "spec_path": req.spec_path,
                "can_retry": True,
            },
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/presentations/open")
def api_presentations_open(req: OpenPowerPointRequest) -> Dict[str, Any]:
    try:
        return open_in_powerpoint(req.filepath)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PowerPointMCPError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


# --- NEC Battle Mode ---
@app.get("/api/nec/cases")
def nec_cases() -> List[Dict[str, Any]]:
    return load_practice_cases()


@app.post("/api/nec/solve")
def nec_solve(req: NecSolveRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return solve_nec_challenge(
            prompt_text=req.prompt_text,
            mode=req.mode,
            case_id=req.case_id,
            case_title=req.case_title,
            duration_minutes=req.duration_minutes,
            model=model,
            generate_exports=req.generate_exports,
        )
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/nec/sessions")
def nec_sessions() -> List[Dict[str, Any]]:
    return db.list_nec_sessions()


# --- NEC Staged Guided Workflow ---
class WorkflowCreateRequest(BaseModel):
    title: str
    mode: str = "case_solver"
    prompt_text: str
    finance_inputs: Optional[Dict[str, Any]] = None


class WorkflowStageRunRequest(BaseModel):
    model: Optional[str] = None


class WorkflowStageApproveRequest(BaseModel):
    edited_data: Dict[str, Any]
    approve: bool = True
    finance_inputs: Optional[Dict[str, Any]] = None


class WorkflowExportRequest(BaseModel):
    slides_override: Optional[List[Dict[str, Any]]] = None


@app.get("/api/nec/workflows")
def api_list_workflows() -> List[Dict[str, Any]]:
    return list_workflows()


@app.post("/api/nec/workflows")
def api_create_workflow(req: WorkflowCreateRequest) -> Dict[str, Any]:
    return create_workflow(req.title, req.mode, req.prompt_text, req.finance_inputs)


@app.get("/api/nec/workflows/{workflow_id}")
def api_get_workflow(workflow_id: str) -> Dict[str, Any]:
    try:
        return get_workflow(workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/nec/workflows/{workflow_id}/stage/{stage_num}/run")
def api_run_workflow_stage(workflow_id: str, stage_num: int, req: WorkflowStageRunRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return run_stage(workflow_id, stage_num, model=model)
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/nec/workflows/{workflow_id}/stage/{stage_num}/approve")
def api_approve_workflow_stage(workflow_id: str, stage_num: int, req: WorkflowStageApproveRequest) -> Dict[str, Any]:
    return update_and_approve_stage(
        workflow_id, stage_num, req.edited_data, approve=req.approve, finance_inputs=req.finance_inputs
    )


@app.post("/api/nec/workflows/{workflow_id}/export")
def api_export_workflow(workflow_id: str, req: WorkflowExportRequest) -> Dict[str, Any]:
    return export_workflow_deliverables(workflow_id, slides_override=req.slides_override)


# --- NEC Command Center ---
class CommandCenterJudgeRequest(BaseModel):
    module: str = "case_battle"
    scenario_title: str
    scenario_prompt: str
    submission_text: str
    member_ids: Optional[List[str]] = None
    restriction_mode: str = "no_ai_no_internet"
    duration_seconds: int = 1800
    use_llm: bool = True


class CommandCenterTwistRequest(BaseModel):
    case_prompt: str
    use_llm: bool = False


class CommandCenterEcellOpsRequest(BaseModel):
    event_name: str
    expected_footfall: int = 2500
    ticket_price_inr: float = 299.0
    sponsorship_target_inr: float = 350000.0
    fixed_ops_cost_inr: float = 220000.0
    team_size: int = 18
    crisis_scenario: Optional[str] = None


class CommandCenterTeamSeedRequest(BaseModel):
    count: int = 18


class CommandCenterTeamRotateRequest(BaseModel):
    rotation_step: Optional[int] = None
    increment: bool = False


class CommandCenterTeamMemberRequest(BaseModel):
    member_id: Optional[str] = None
    name: str
    primary_role: str
    backup_role: str
    skills: Dict[str, int] = Field(default_factory=dict)
    is_backup: bool = False


class CommandCenterFinalsRequest(BaseModel):
    title: str
    restriction_mode: str = "no_device_pen_paper"
    member_ids: List[str] = Field(default_factory=list)
    round_submissions: List[Dict[str, Any]] = Field(default_factory=list)
    use_llm: bool = True


class CommandCenterVaultRequest(BaseModel):
    title: str
    content: str
    provenance: str = "historical_account"
    source_label: str = "Manual Entry"


@app.get("/api/nec/command-center/overview")
def api_nec_command_center_overview() -> Dict[str, Any]:
    members = list_members()
    step = get_persisted_rotation_step()
    role_info = allocate_and_rotate_roles() if members else None
    return {
        "restriction_modes": RESTRICTION_MODES,
        "arena_formats": ARENA_FORMATS,
        "roles_catalog": ROLES_CATALOG,
        "members": members,
        "rotation_step": step,
        "role_assignments": role_info,
        "dashboard": get_performance_dashboard(),
        "vault_entries": list_vault_entries(),
        "finals_runs": list_finals_runs(limit=15),
        "attempts": list_attempts(limit=25),
    }


@app.post("/api/nec/command-center/judge-evaluate")
def api_nec_command_center_judge(req: CommandCenterJudgeRequest) -> Dict[str, Any]:
    return evaluate_submission_with_judge(
        module=req.module,
        scenario_title=req.scenario_title,
        scenario_prompt=req.scenario_prompt,
        submission_text=req.submission_text,
        member_ids=req.member_ids,
        restriction_mode=req.restriction_mode,
        duration_seconds=req.duration_seconds,
        use_llm=req.use_llm,
    )


@app.post("/api/nec/command-center/twist")
def api_nec_command_center_twist(req: CommandCenterTwistRequest) -> Dict[str, Any]:
    return generate_surprise_twist(req.case_prompt, use_llm=req.use_llm)


@app.post("/api/nec/command-center/ecell-ops")
def api_nec_command_center_ecell_ops(req: CommandCenterEcellOpsRequest) -> Dict[str, Any]:
    return run_ecell_operations_plan(
        event_name=req.event_name,
        expected_footfall=req.expected_footfall,
        ticket_price_inr=req.ticket_price_inr,
        sponsorship_target_inr=req.sponsorship_target_inr,
        fixed_ops_cost_inr=req.fixed_ops_cost_inr,
        team_size=req.team_size,
        crisis_scenario=req.crisis_scenario,
    )


@app.post("/api/nec/command-center/team/seed")
def api_nec_command_center_team_seed(req: CommandCenterTeamSeedRequest) -> Dict[str, Any]:
    members = seed_team_roster(count=req.count)
    return {"count": len(members), "members": members}


@app.post("/api/nec/command-center/team/rotate")
def api_nec_command_center_team_rotate(req: CommandCenterTeamRotateRequest) -> Dict[str, Any]:
    return allocate_and_rotate_roles(rotation_step=req.rotation_step, increment=req.increment)


@app.post("/api/nec/command-center/team/member")
def api_nec_command_center_team_member(req: CommandCenterTeamMemberRequest) -> Dict[str, Any]:
    return upsert_member(
        name=req.name,
        primary_role=req.primary_role,
        backup_role=req.backup_role,
        skills=req.skills,
        is_backup=req.is_backup,
        member_id=req.member_id,
    )


@app.post("/api/nec/command-center/finals")
def api_nec_command_center_finals(req: CommandCenterFinalsRequest) -> Dict[str, Any]:
    return run_finals_simulation(
        title=req.title,
        restriction_mode=req.restriction_mode,
        member_ids=req.member_ids,
        round_submissions=req.round_submissions,
        use_llm=req.use_llm,
    )


@app.post("/api/nec/command-center/vault")
def api_nec_command_center_vault(req: CommandCenterVaultRequest) -> Dict[str, Any]:
    return ingest_nec_knowledge(
        title=req.title,
        content=req.content,
        provenance=req.provenance,
        source_label=req.source_label,
    )


# --- Knowledge Vault ---
@app.get("/api/knowledge/documents")
def list_documents() -> List[Dict[str, Any]]:
    return db.list_documents()


@app.post("/api/knowledge/reindex")
def reindex_library() -> Dict[str, Any]:
    return retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)


@app.post("/api/knowledge/upload")
async def upload_document(file: UploadFile = File(...), category: str = Form("uploaded")) -> Dict[str, Any]:
    settings.KNOWLEDGE_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    target_dir = settings.KNOWLEDGE_LIBRARY_DIR / category
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / Path(file.filename or "upload.txt").name
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        return retrieval_engine.index_file(dest, category=category)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/knowledge/search")
def search_knowledge(req: SearchRequest) -> List[Dict[str, Any]]:
    return retrieval_engine.search(query=req.query, top_k=req.top_k, category=req.category)


# --- Training Lab ---
@app.post("/api/training/prepare-starter")
def training_prepare_starter() -> Dict[str, Any]:
    return create_starter_business_dataset()


@app.post("/api/training/run")
def training_run(req: TrainingRunRequest) -> Dict[str, Any]:
    try:
        return run_lora_training(
            dataset_name=req.dataset_name,
            iters=req.iters,
            lora_layers=req.lora_layers,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/training/adapters")
def training_adapters() -> Dict[str, Any]:
    return {"adapters": list_adapters(), "runs": db.list_training_runs()}


# --- Generated Outputs ---
@app.get("/api/outputs")
def list_outputs() -> List[Dict[str, Any]]:
    return db.list_generated_files()


@app.get("/api/outputs/download")
def download_output(path: str) -> FileResponse:
    outputs_root = settings.OUTPUTS_DIR.resolve()
    raw = Path(path)
    if raw.is_absolute():
        target = raw.resolve()
    elif str(raw).startswith("outputs/"):
        target = (settings.BASE_DIR / raw).resolve()
    else:
        target = (outputs_root / raw).resolve()

    if not target.is_relative_to(outputs_root) or not target.is_file() or target.stat().st_size == 0:
        raise HTTPException(status_code=404, detail="Output file not found")
    return FileResponse(path=str(target), filename=target.name)
