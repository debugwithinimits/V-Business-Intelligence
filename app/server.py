from contextlib import asynccontextmanager
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from urllib.parse import urlparse

from agents.startup_lab import STARTUP_MODULES, run_startup_lab
from core.config import settings
from core.database import db
from core.resource_manager import apply_offline_environment, resource_manager
from core.secrets import set_api_key
from finance.engine import (
    FinancialInputs,
    compute_financial_model,
    export_financial_workbook,
    verify_financial_model,
)
from inference.engine_router import inference_router
from inference.ollama_client import OllamaOfflineError, ollama_client
from nec.engine import load_practice_cases, solve_nec_challenge
from nec.workflow import (
    create_workflow,
    export_workflow_deliverables,
    get_workflow,
    list_workflows,
    run_stage,
    update_and_approve_stage,
)
from presentations.generator import create_docx, create_pptx, export_to_pdf
from research.engine import run_deep_research
from retrieval.engine import retrieval_engine
from training.lab import (
    create_starter_business_dataset,
    list_adapters,
    prepare_instruction_dataset,
    run_lora_training,
)

from council.engine import get_provider_status, run_council, synthesize_browser_responses
from tools_hub.registry import add_repo, discover_skills, list_installed_tools, list_repos, run_rtk_command

apply_offline_environment()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if retrieval_engine.stats()["total_documents"] == 0:
        retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)
    yield


app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan)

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
            raw = await websocket.receive_text()
            if raw.startswith("{"):
                import json as _json
                try:
                    req_data = _json.loads(raw)
                    if req_data.get("action") == "ask" and req_data.get("message"):
                        await websocket.send_json({"type": "stage", "status": "retrieving"})
                        hits = retrieval_engine.search(req_data["message"], top_k=4)
                        ctx = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)
                        prompt = f"Local Context:\n{ctx}\n\nQuestion: {req_data['message']}" if ctx else req_data["message"]
                        await websocket.send_json({"type": "stage", "status": "generating"})
                        res = ollama_client.generate(prompt=prompt, model=req_data.get("model"))
                        await websocket.send_json({"type": "done", "reply": res["response"], "model": res["model"], "tokens_per_sec": res["tokens_per_sec"]})
                        continue
                except Exception as exc:
                    await websocket.send_json({"type": "error", "detail": str(exc)})
                    continue
            await websocket.send_json({"type": "ack", "echo": raw[:200]})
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


# --- Startup Hook handled via lifespan ---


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
    active_model = db.get_setting("active_model", settings.DEFAULT_MODEL)
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "offline_mode": settings.OFFLINE_MODE,
        "ollama_healthy": ollama_ok,
        "active_model": active_model,
        "installed_models": [m.get("name") for m in models],
        "running_models": [m.get("name") for m in running],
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
    target = Path(path).resolve()
    if not str(target).startswith(str(settings.OUTPUTS_DIR.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Output file not found")
    return FileResponse(path=str(target), filename=target.name)


# --- Multi-LLM Council ---
class CouncilRunRequest(BaseModel):
    topic: str
    members: List[Dict[str, str]]
    judge_model: Optional[str] = None
    use_rag: bool = True
    allow_external: bool = False


class CouncilKeyRequest(BaseModel):
    provider: str
    api_key: str


class CouncilSynthesizeRequest(BaseModel):
    topic: str
    responses: List[Dict[str, str]]
    judge_model: Optional[str] = None


@app.get("/api/council/providers")
def council_providers() -> List[Dict[str, Any]]:
    return get_provider_status()


@app.post("/api/council/keys")
def council_save_key(req: CouncilKeyRequest) -> Dict[str, Any]:
    configured = set_api_key(req.provider, req.api_key)
    return {"status": "saved", "provider": req.provider, "configured": configured, "storage": "macos_keychain"}


@app.post("/api/council/run")
def council_run(req: CouncilRunRequest) -> Dict[str, Any]:
    judge = req.judge_model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    return run_council(
        topic=req.topic,
        members=req.members,
        judge_model=judge,
        use_rag=req.use_rag,
        allow_external=req.allow_external,
    )


@app.post("/api/council/synthesize")
def council_synthesize(req: CouncilSynthesizeRequest) -> Dict[str, Any]:
    judge = req.judge_model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return synthesize_browser_responses(topic=req.topic, responses=req.responses, judge_model=judge)
    except (ValueError, OllamaOfflineError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Tools, Skills & Repos Hub ---
class RepoAddRequest(BaseModel):
    name: str
    location: str
    index_into_vault: bool = False


class RtkRunRequest(BaseModel):
    subcommand: str = "git status"
    target_dir: Optional[str] = None


@app.get("/api/hub/overview")
def hub_overview() -> Dict[str, Any]:
    return {
        "tools": list_installed_tools(),
        "skills": discover_skills(),
        "repos": list_repos(),
    }


@app.post("/api/hub/repos")
def hub_add_repo(req: RepoAddRequest) -> Dict[str, Any]:
    return add_repo(name=req.name, path_or_url=req.location, index_into_vault=req.index_into_vault)


@app.post("/api/hub/rtk")
def hub_run_rtk(req: RtkRunRequest) -> Dict[str, Any]:
    try:
        return run_rtk_command(subcommand=req.subcommand, target_dir=req.target_dir)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- AirLLM Heavy Local Models (Merged lyogavin/airllm) ---
class AirLLMDownloadRequest(BaseModel):
    repo_id: str


class AirLLMRunRequest(BaseModel):
    prompt: str
    model: str
    max_new_tokens: int = 64
    fallback_to_ollama: bool = False


@app.get("/api/airllm/status")
def airllm_status() -> Dict[str, Any]:
    from inference.airllm_adapter import airllm_adapter
    return {
        "available": airllm_adapter.is_available(),
        "local_models": airllm_adapter.list_local_models(),
        "macos_supported_architectures": ["LlamaForCausalLM", "MistralForCausalLM"],
        "recommended_repos": [
            "mlx-community/Llama-3.2-1B-Instruct-4bit",
            "mistralai/Mistral-7B-Instruct-v0.3",
            "meta-llama/Llama-3.1-70B-Instruct",
        ],
    }


@app.post("/api/airllm/download")
def airllm_download(req: AirLLMDownloadRequest) -> Dict[str, Any]:
    from inference.airllm_adapter import AirLLMError, airllm_adapter
    try:
        return airllm_adapter.download_model(req.repo_id)
    except AirLLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/airllm/run")
def airllm_run(req: AirLLMRunRequest) -> Dict[str, Any]:
    try:
        return inference_router.generate(
            prompt=req.prompt,
            backend="airllm",
            model=req.model,
            fallback_to_ollama=req.fallback_to_ollama,
            max_new_tokens=req.max_new_tokens,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class MLXRunRequest(BaseModel):
    prompt: str
    model: Optional[str] = None
    max_tokens: int = 512


@app.post("/api/mlx/run")
def mlx_run(req: MLXRunRequest) -> Dict[str, Any]:
    try:
        return inference_router.generate(
            prompt=req.prompt,
            backend="mlx",
            model=req.model,
            fallback_to_ollama=True,
            max_tokens=req.max_tokens,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
