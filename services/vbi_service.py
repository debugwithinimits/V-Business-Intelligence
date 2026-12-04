"""Reusable application service layer wrapping all existing VBI engines without duplication."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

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
from inference.ollama_client import OllamaOfflineError, ollama_client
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
from nec.engine import load_practice_cases, solve_nec_challenge
from nec.storage import (
    list_attempts,
    list_finals_runs,
    list_members,
    list_vault_entries,
    upsert_member,
)
from nec.workflow import (
    create_workflow,
    export_workflow_deliverables,
    get_workflow,
    list_workflows,
    run_stage,
    update_and_approve_stage,
)
from presentations.ai_creator import (
    create_presentation_from_prompt,
    retry_presentation_from_saved_spec,
)
from presentations.coach import generate_coaching_package
from presentations.color_intelligence import list_palette_presets
from presentations.editor import apply_conversational_edit
from presentations.generator import create_docx, create_pptx, export_to_pdf
from presentations.matcher import recommend_theme
from presentations.memory import list_design_presets, save_design_preset
from presentations.ppt_mcp_client import (
    PowerPointMCPError,
    open_in_powerpoint,
    probe_ppt_mcp_status,
)
from presentations.quality_checker import audit_presentation
from presentations.slide_engine import (
    export_full_presentation_bundle,
    list_deck_versions,
    render_themed_pptx,
)
from presentations.storyteller import build_story_deck
from presentations.style_intelligence import list_visual_styles
from presentations.template_library import (
    TEMPLATE_CATEGORIES,
    get_template,
    import_user_template,
    list_templates,
)
from presentations.template_universe import CATEGORIES, search_catalog, universe_stats
from presentations.typography import list_typography_presets
from presentations.visual_inspector import inspect_pptx_visually
from research.engine import run_deep_research
from retrieval.engine import retrieval_engine
from training.lab import (
    create_starter_business_dataset,
    list_adapters,
    run_lora_training,
)


class VBIService:
    """Stateless facade over existing VBI engines for TUI and API consumers."""

    # --- System & Diagnostics ---
    def get_system_status(self) -> Dict[str, Any]:
        apply_offline_environment()
        models: List[Dict[str, Any]] = []
        running: List[Dict[str, Any]] = []
        ollama_ok = False
        ollama_err = ""
        try:
            models = ollama_client.list_models()
            running = ollama_client.get_running_models()
            ollama_ok = True
        except Exception as exc:
            ollama_err = str(exc)

        ppt_status = probe_ppt_mcp_status()
        res_stats = resource_manager.get_system_stats()
        active_model = db.get_setting("active_model", settings.DEFAULT_MODEL)
        return {
            "offline_mode": True,
            "ollama_ok": ollama_ok,
            "ollama_error": ollama_err,
            "active_model": active_model,
            "available_models": [m.get("name") or m.get("model") for m in models],
            "running_models": [m.get("name") or m.get("model") for m in running],
            "resources": res_stats,
            "ppt_mcp": ppt_status,
            "vault_docs_count": len(db.list_documents()),
            "outputs_count": len(db.list_generated_files()),
        }

    def set_active_model(self, model_name: str) -> str:
        db.set_setting("active_model", model_name)
        return model_name

    def unload_all_models(self) -> None:
        ollama_client.unload_all_models()

    def ask_quick(self, prompt: str, model: Optional[str] = None, use_vault: bool = True) -> Dict[str, Any]:
        target_model = model or db.get_setting("active_model", settings.DEFAULT_MODEL)
        context_hits = retrieval_engine.search(prompt, top_k=4) if use_vault else []
        ctx_text = "\n".join(
            f"[{h['filename']}, p.{h['page_number']}] {h['text'][:350]}" for h in context_hits
        )
        full_prompt = (
            f"Local Knowledge Context:\n{ctx_text}\n\nUser Question: {prompt}"
            if ctx_text
            else prompt
        )
        res = ollama_client.generate(
            prompt=full_prompt,
            model=target_model,
            system="You are V Business Intelligence operating 100% offline. Cite local sources when provided.",
        )
        return {"model": target_model, "response": res.get("response", ""), "citations": context_hits}

    # --- Presentations & Template Library ---
    def get_ppt_mcp_status(self) -> Dict[str, Any]:
        return probe_ppt_mcp_status()

    def create_presentation(
        self,
        prompt: str,
        render_engine: str = "powerpoint_mcp",
        use_vault: bool = True,
        template_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return create_presentation_from_prompt(
            prompt=prompt,
            render_engine=render_engine,
            use_vault=use_vault,
            template_id=template_id,
        )

    def retry_presentation(self, spec_path: str, render_engine: str = "powerpoint_mcp") -> Dict[str, Any]:
        return retry_presentation_from_saved_spec(spec_path=spec_path, render_engine=render_engine)

    def edit_presentation(
        self,
        spec_path: str,
        instruction: str,
        palette_desc: Optional[str] = None,
        typography_desc: Optional[str] = None,
        style_desc: Optional[str] = None,
    ) -> Dict[str, Any]:
        return apply_conversational_edit(
            spec_path=spec_path,
            instruction=instruction,
            palette_desc=palette_desc,
            typography_desc=typography_desc,
            style_desc=style_desc,
        )

    def open_presentation(self, filepath: str) -> Dict[str, Any]:
        return open_in_powerpoint(filepath)

    def list_templates(
        self, category: Optional[str] = None, search: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return list_templates(category=category or "All Templates", q=search or "")

    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        return get_template(template_id)

    def import_template_file(self, filepath: str) -> Dict[str, Any]:
        p = Path(filepath).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Template file not found: {filepath}")
        return import_user_template(p.name, p.read_bytes())

    def get_design_options(self) -> Dict[str, Any]:
        return {
            "palettes": list_palette_presets(),
            "typography": list_typography_presets(),
            "styles": list_visual_styles(),
            "saved_presets": list_design_presets(),
            "template_categories": TEMPLATE_CATEGORIES,
            "universe_stats": universe_stats(),
            "universe_categories": CATEGORIES,
        }

    def save_design_preset(self, name: str, design: Dict[str, Any]) -> Dict[str, Any]:
        return save_design_preset(name, design)

    def search_universe(self, category: Optional[str] = None, query: Optional[str] = None) -> List[Dict[str, Any]]:
        return search_catalog(category=category, query=query)

    def audit_deck(self, slides: List[Dict[str, Any]], theme_id: Optional[str] = None) -> Dict[str, Any]:
        return audit_presentation(slides, theme_id=theme_id)

    def inspect_deck_visually(self, pptx_path: str | Path) -> Dict[str, Any]:
        return inspect_pptx_visually(Path(pptx_path))

    def list_deck_versions(self, deck_id: str) -> List[Dict[str, Any]]:
        return list_deck_versions(deck_id)

    # --- Deep Research ---
    def run_research(
        self, question: str, model: Optional[str] = None, export_docx: bool = True
    ) -> Dict[str, Any]:
        target = model or db.get_setting("active_model", settings.DEFAULT_MODEL)
        return run_deep_research(question=question, model=target, export_docx=export_docx)

    def list_research_history(self) -> List[Dict[str, Any]]:
        return db.list_research_reports()

    # --- Financial Studio & Reality Engine ---
    def run_financial_model(self, params: Dict[str, Any], export_xlsx: bool = True) -> Dict[str, Any]:
        inp = FinancialInputs(**params)
        model = compute_financial_model(inp)
        checks = verify_financial_model(model)
        out = {"model": model, "verification": checks}
        if export_xlsx:
            out["xlsx_path"] = export_financial_workbook(model)
        return out

    def run_reality_model(self, params: Dict[str, Any], export_xlsx: bool = True) -> Dict[str, Any]:
        inp = RealityFinancialInputs(**params)
        model = compute_reality_model(inp)
        scenarios = run_four_scenarios(inp)
        sensitivity = run_sensitivity_analysis(inp)
        checks = run_reality_checks(model)
        assumptions = build_assumption_register(inp)
        out = {
            "model": model,
            "scenarios": scenarios,
            "sensitivity": sensitivity,
            "reality_checks": checks,
            "assumptions": assumptions,
        }
        if export_xlsx:
            out["xlsx_path"] = export_reality_workbook(model, scenarios, sensitivity)
        return out

    def run_decision_matrix(self) -> Dict[str, Any]:
        strategies = campuscycle_five_strategies()
        return {"strategies": strategies, "comparison": compare_strategies(strategies)}

    # --- Startup Lab ---
    def list_startup_modules(self) -> Dict[str, Any]:
        return STARTUP_MODULES

    def run_startup_module(
        self, module_key: str, idea: str, model: Optional[str] = None
    ) -> Dict[str, Any]:
        target = model or db.get_setting("active_model", settings.DEFAULT_MODEL)
        return run_startup_lab(module_key=module_key, idea_text=idea, model=target)

    def list_startup_projects(self) -> List[Dict[str, Any]]:
        with db.connect() as c:
            rows = c.execute("SELECT * FROM startup_projects ORDER BY created_at DESC LIMIT 25").fetchall()
            return [dict(r) for r in rows]

    # --- Knowledge Vault ---
    def list_vault_documents(self) -> List[Dict[str, Any]]:
        return db.list_documents()

    def search_vault(
        self, query: str, top_k: int = 6, category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return retrieval_engine.search(query=query, top_k=top_k, category=category)

    def reindex_vault(self) -> Dict[str, Any]:
        return retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)

    def ingest_vault_file(self, filepath: str, category: str = "uploaded") -> Dict[str, Any]:
        src = Path(filepath).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"File not found: {filepath}")
        target_dir = settings.KNOWLEDGE_LIBRARY_DIR / category
        target_dir.mkdir(parents=True, exist_ok=True)
        dest = target_dir / src.name
        if src != dest:
            dest.write_bytes(src.read_bytes())
        return retrieval_engine.index_file(dest, category=category)

    # --- NEC Battle Mode ---
    def list_nec_cases(self) -> List[Dict[str, Any]]:
        return load_practice_cases()

    def solve_nec_quick(
        self,
        prompt_text: str,
        mode: str = "case_solver",
        case_id: Optional[str] = None,
        duration_minutes: int = 30,
        generate_exports: bool = True,
    ) -> Dict[str, Any]:
        model = db.get_setting("active_model", settings.DEFAULT_MODEL)
        return solve_nec_challenge(
            prompt_text=prompt_text,
            mode=mode,
            case_id=case_id,
            duration_minutes=duration_minutes,
            model=model,
            generate_exports=generate_exports,
        )

    def list_nec_workflows(self) -> List[Dict[str, Any]]:
        return list_workflows()

    def create_nec_workflow(
        self, title: str, mode: str, prompt_text: str, finance_inputs: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return create_workflow(title=title, mode=mode, prompt_text=prompt_text, finance_inputs=finance_inputs)

    def get_nec_workflow(self, workflow_id: str) -> Dict[str, Any]:
        return get_workflow(workflow_id)

    def run_nec_workflow_stage(self, workflow_id: str, stage_num: int) -> Dict[str, Any]:
        model = db.get_setting("active_model", settings.DEFAULT_MODEL)
        return run_stage(workflow_id, stage_num, model=model)

    def approve_nec_workflow_stage(
        self, workflow_id: str, stage_num: int, edited_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        return update_and_approve_stage(workflow_id, stage_num, edited_data, approve=True)

    def export_nec_workflow(self, workflow_id: str) -> Dict[str, Any]:
        return export_workflow_deliverables(workflow_id)

    # --- NEC Command Center ---
    def get_nec_command_center_overview(self) -> Dict[str, Any]:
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

    def inject_nec_twist(self, case_prompt: str) -> Dict[str, Any]:
        return generate_surprise_twist(case_prompt, use_llm=False)

    def evaluate_nec_judge(
        self,
        module: str,
        scenario_title: str,
        scenario_prompt: str,
        submission_text: str,
        member_ids: Optional[List[str]] = None,
        restriction_mode: str = "no_ai_no_internet",
        duration_seconds: int = 1800,
        use_llm: bool = True,
    ) -> Dict[str, Any]:
        return evaluate_submission_with_judge(
            module=module,
            scenario_title=scenario_title,
            scenario_prompt=scenario_prompt,
            submission_text=submission_text,
            member_ids=member_ids,
            restriction_mode=restriction_mode,
            duration_seconds=duration_seconds,
            use_llm=use_llm,
        )

    def run_ecell_ops(
        self,
        event_name: str,
        expected_footfall: int = 2500,
        ticket_price_inr: float = 299.0,
        sponsorship_target_inr: float = 350000.0,
        fixed_ops_cost_inr: float = 220000.0,
        team_size: int = 18,
        crisis_scenario: Optional[str] = None,
    ) -> Dict[str, Any]:
        return run_ecell_operations_plan(
            event_name=event_name,
            expected_footfall=expected_footfall,
            ticket_price_inr=ticket_price_inr,
            sponsorship_target_inr=sponsorship_target_inr,
            fixed_ops_cost_inr=fixed_ops_cost_inr,
            team_size=team_size,
            crisis_scenario=crisis_scenario,
        )

    def seed_nec_team(self, count: int = 18) -> List[Dict[str, Any]]:
        return seed_team_roster(count=count)

    def rotate_nec_team(
        self, rotation_step: Optional[int] = None, increment: bool = False
    ) -> Dict[str, Any]:
        return allocate_and_rotate_roles(rotation_step=rotation_step, increment=increment)

    def upsert_nec_member(
        self,
        name: str,
        primary_role: str,
        backup_role: str,
        skills: Optional[Dict[str, int]] = None,
        is_backup: bool = False,
        member_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return upsert_member(
            name=name,
            primary_role=primary_role,
            backup_role=backup_role,
            skills=skills or {"structuring": 7, "finance": 7, "pitching": 7, "operations": 7},
            is_backup=is_backup,
            member_id=member_id,
        )

    def run_nec_finals(
        self,
        title: str,
        restriction_mode: str,
        member_ids: List[str],
        round_submissions: List[Dict[str, Any]],
        use_llm: bool = True,
    ) -> Dict[str, Any]:
        return run_finals_simulation(
            title=title,
            restriction_mode=restriction_mode,
            member_ids=member_ids,
            round_submissions=round_submissions,
            use_llm=use_llm,
        )

    def ingest_nec_vault(
        self, title: str, content: str, provenance: str = "historical_account", source_label: str = "TUI Entry"
    ) -> Dict[str, Any]:
        return ingest_nec_knowledge(
            title=title, content=content, provenance=provenance, source_label=source_label
        )

    # --- MLX Training Lab & Outputs ---
    def prepare_starter_dataset(self) -> Dict[str, Any]:
        return create_starter_business_dataset()

    def run_training(self, dataset_name: str = "vbi_business_starter", iters: int = 60, lora_layers: int = 8) -> Dict[str, Any]:
        return run_lora_training(dataset_name=dataset_name, iters=iters, lora_layers=lora_layers)

    def list_training_status(self) -> Dict[str, Any]:
        return {"adapters": list_adapters(), "runs": db.list_training_runs()}

    def list_outputs(self, limit: int = 50) -> List[Dict[str, Any]]:
        return db.list_generated_files()[:limit]


vbi_service = VBIService()
