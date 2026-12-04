"""Conversational PowerPoint Editor with targeted MCP operations & version history."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from presentations.ai_creator import _llm_json, _sanitize_chart, _sanitize_table, _slugify
from presentations.color_intelligence import resolve_palette_from_description
from presentations.ppt_mcp_client import (
    PPT_MCP_PYTHON,
    PowerPointMCPError,
    _make_download_url,
    generate_pitch_desk,
    ppt_mcp_manager,
)
from presentations.style_intelligence import resolve_visual_style
from presentations.typography import recommend_typography
from presentations.version_history import (
    list_versions,
    redo_version,
    restore_version,
    snapshot_version,
    undo_version,
)


def _find_active_pptx(run_dir: Path, spec: Dict[str, Any]) -> Path:
    slug = _slugify(spec.get("title", "presentation"))
    candidate = run_dir / f"{slug}.pptx"
    if candidate.exists():
        return candidate
    found = list(run_dir.glob("*.pptx"))
    if found:
        return found[0]
    return candidate


def _parse_slide_indices(text: str, total: int) -> List[int]:
    txt = text.lower()
    if "cover" in txt or "title slide" in txt:
        return [1]
    rng = re.search(r"slides?\s+(\d+)\s*[-–to]+\s*(\d+)", txt)
    if rng:
        a, b = int(rng.group(1)), int(rng.group(2))
        return [i for i in range(max(1, a), min(total, b) + 1)]
    singles = [int(m) for m in re.findall(r"slide\s+(\d+)", txt)]
    if singles:
        return [i for i in singles if 1 <= i <= total]
    return []


def _understand_edit_intent(instruction: str, spec: Dict[str, Any]) -> Dict[str, Any]:
    txt = (instruction or "").strip().lower()
    total = len(spec.get("slides", []))

    # Fast deterministic checks for undo / redo / restore
    if re.fullmatch(r"(undo|undo last change|revert)", txt):
        return {"action": "undo"}
    if re.fullmatch(r"(redo|redo change)", txt):
        return {"action": "redo"}
    m_rest = re.search(r"restore\s+(?:version\s+)?v?(\d+)", txt)
    if m_rest:
        return {"action": "restore", "version": int(m_rest.group(1))}

    system = (
        "You are a PowerPoint editing intent parser. Given an existing presentation outline and a user edit request, "
        "return ONLY valid JSON with keys: action, slide_indices, target_description, count. "
        "action MUST be one of: change_palette, change_fonts, apply_style, modify_chart, redesign_slides, add_slides, delete_slides, condense_text. "
        "slide_indices is a list of 1-based slide numbers affected (empty list [] means whole deck). "
        "count is integer (for add_slides, default 1)."
    )
    outline_str = "\n".join(f"Slide {s['slide_index']}: {s['title']} ({s.get('visual_type')})" for s in spec.get("slides", []))
    user_p = f"Current Deck ({total} slides):\n{outline_str}\n\nUser Edit Request: {instruction}\n\nReturn JSON only."
    data, model_used = _llm_json(user_p, system=system, temperature=0.15)
    action = str(data.get("action") or "redesign_slides").strip().lower()
    indices = [int(i) for i in (data.get("slide_indices") or []) if isinstance(i, (int, float)) and 1 <= int(i) <= total]
    if not indices:
        indices = _parse_slide_indices(instruction, total)
    return {
        "action": action,
        "slide_indices": indices,
        "target_description": str(data.get("target_description") or instruction),
        "count": max(1, min(5, int(data.get("count") or 1))),
        "model_used": model_used,
    }


def _rewrite_slides_with_ollama(instruction: str, spec: Dict[str, Any], target_indices: List[int]) -> List[Dict[str, Any]]:
    by_idx = {int(s["slide_index"]): s for s in spec.get("slides", [])}
    targets = [by_idx[i] for i in target_indices if i in by_idx]
    system = (
        "You are an expert presentation editor. Apply the user's edit request ONLY to the provided target slides, "
        "keeping the slide_index and core topic intact unless asked to change it. Return ONLY valid JSON: {\"slides\": [...]}. "
        "Each slide has: slide_index, visual_type ('hero_cover'|'kpi_strip'|'chart_analysis'|'comparison_table'|'diagram_flow'|'two_column_cards'|'timeline_roadmap'), "
        "title, subtitle, bullets (3-4 crisp points), kpis, diagram_steps, chart, table, notes."
    )
    user_p = (
        f"Edit instruction: {instruction}\n"
        f"Target slides to update:\n{json.dumps(targets, indent=2)}\n\nReturn updated JSON only."
    )
    data, _ = _llm_json(user_p, system=system, temperature=0.25)
    updated_map = {int(s.get("slide_index", 0)): s for s in (data.get("slides") or []) if isinstance(s, dict)}
    out: List[Dict[str, Any]] = []
    for t in targets:
        idx = int(t["slide_index"])
        u = updated_map.get(idx, {})
        merged = dict(t)
        for k in ("visual_type", "title", "subtitle", "bullets", "kpis", "diagram_steps", "notes"):
            if u.get(k) is not None:
                merged[k] = u[k]
        if "chart" in u:
            merged["chart"] = _sanitize_chart(u["chart"])
        if "table" in u:
            merged["table"] = _sanitize_table(u["table"])
        out.append(merged)
    return out


def _generate_new_slides_with_ollama(instruction: str, spec: Dict[str, Any], count: int) -> List[Dict[str, Any]]:
    start_idx = len(spec.get("slides", [])) + 1
    system = (
        f"You are an expert presentation designer. Generate {count} NEW slide(s) to append to this presentation, "
        f"starting at slide_index={start_idx}. Return ONLY valid JSON: {{\"slides\": [...]}} with full slide fields "
        "(slide_index, visual_type, title, subtitle, bullets, kpis, diagram_steps, chart, table, notes)."
    )
    user_p = (
        f"Presentation Title: {spec.get('title')}\n"
        f"Instruction: {instruction}\n"
        f"Generate {count} slide(s) starting at slide_index={start_idx}. Return JSON only."
    )
    data, _ = _llm_json(user_p, system=system, temperature=0.3)
    raw = data.get("slides") or []
    out: List[Dict[str, Any]] = []
    for offset in range(count):
        s = raw[offset] if offset < len(raw) and isinstance(raw[offset], dict) else {}
        out.append({
            "slide_index": start_idx + offset,
            "role": "added",
            "visual_type": s.get("visual_type") or "chart_analysis",
            "title": str(s.get("title") or f"Additional Analysis {offset + 1}"),
            "subtitle": str(s.get("subtitle") or ""),
            "bullets": [str(b) for b in (s.get("bullets") or ["Key insight 1", "Key insight 2", "Key insight 3"])][:5],
            "kpis": s.get("kpis") if isinstance(s.get("kpis"), list) else [],
            "diagram_steps": s.get("diagram_steps") if isinstance(s.get("diagram_steps"), list) else [],
            "chart": _sanitize_chart(s.get("chart")),
            "table": _sanitize_table(s.get("table")),
            "notes": str(s.get("notes") or f"Present {s.get('title', 'new slide')}."),
        })
    return out


def apply_conversational_edit(
    spec_path: str,
    instruction: str = "",
    palette_desc: Optional[str] = None,
    typography_desc: Optional[str] = None,
    style_desc: Optional[str] = None,
) -> Dict[str, Any]:
    """Apply a targeted conversational or design-panel edit to an existing PowerPoint presentation."""
    p = Path(spec_path).resolve()
    if not p.is_relative_to(settings.OUTPUTS_DIR.resolve()) or not p.is_file():
        raise FileNotFoundError(f"Presentation spec not found: {spec_path}")

    run_dir = p.parent
    spec = json.loads(p.read_text(encoding="utf-8"))
    active_pptx = _find_active_pptx(run_dir, spec)
    active_pdf = active_pptx.with_suffix(".pdf")

    # Ensure v001 original snapshot exists before first edit
    manifest = list_versions(run_dir)
    if not manifest["versions"]:
        snapshot_version(run_dir, spec, active_pptx, active_pdf, note="Original generated presentation")

    # Direct design-panel overrides if provided without natural-language ambiguity
    if palette_desc and not instruction.strip():
        intent = {"action": "change_palette", "slide_indices": [], "target_description": palette_desc}
    elif typography_desc and not instruction.strip():
        intent = {"action": "change_fonts", "slide_indices": [], "target_description": typography_desc}
    elif style_desc and not instruction.strip():
        intent = {"action": "apply_style", "slide_indices": [], "target_description": style_desc}
    else:
        intent = _understand_edit_intent(instruction, spec)

    action = intent["action"]

    # Handle Undo / Redo / Restore
    if action in ("undo", "redo", "restore"):
        if action == "undo":
            res_v = undo_version(run_dir, active_pptx, active_pdf)
        elif action == "redo":
            res_v = redo_version(run_dir, active_pptx, active_pdf)
        else:
            res_v = restore_version(run_dir, intent["version"], active_pptx, active_pdf)

        reopen = ppt_mcp_manager.send_command({"action": "open_presentation", "file_path": str(active_pptx)}, timeout=60.0)
        if not reopen.get("ok"):
            raise PowerPointMCPError(reopen.get("error", "Failed to reopen restored presentation in PowerPoint."))
        new_spec = res_v["spec"]
        return {
            "action": action,
            "note": f"Restored v{res_v['version']:03d}: {res_v['note']}",
            "title": new_spec.get("title"),
            "subtitle": new_spec.get("subtitle"),
            "brief": new_spec.get("brief"),
            "design": new_spec.get("design"),
            "slides": new_spec.get("slides", []),
            "slide_count": len(new_spec.get("slides", [])),
            "filepath": str(active_pptx),
            "download_url": _make_download_url(active_pptx),
            "pdf_filepath": str(active_pdf) if active_pdf.exists() else None,
            "pdf_download_url": _make_download_url(active_pdf) if active_pdf.exists() else None,
            "spec_path": str(p),
            "run_dir": str(run_dir),
            "versions": res_v["manifest"],
            "mcp_verification": reopen,
        }

    # Prepare targeted edit payload
    design = dict(spec.get("design") or {})
    slides = list(spec.get("slides") or [])
    indices: List[int] = intent.get("slide_indices") or []
    daemon_payload: Dict[str, Any] = {
        "pptx_path": str(active_pptx),
        "pdf_path": str(active_pdf),
        "deck_spec": spec,
    }
    note = instruction or palette_desc or typography_desc or style_desc or action

    if action == "change_palette":
        pal = resolve_palette_from_description(intent.get("target_description") or instruction)
        design.update(pal)
        spec["design"] = design
        daemon_payload["op"] = "change_palette"
        daemon_payload["slide_indices"] = indices or [s["slide_index"] for s in slides]

    elif action == "change_fonts":
        typo = recommend_typography(intent.get("target_description") or instruction)
        design.update(typo)
        spec["design"] = design
        daemon_payload["op"] = "replace_fonts"
        daemon_payload["title_font"] = typo["title_font"]
        daemon_payload["body_font"] = typo["body_font"]

    elif action == "apply_style":
        styled = resolve_visual_style(intent.get("target_description") or instruction)
        if indices:
            # Apply style only to selected slides
            for s in slides:
                if s["slide_index"] in indices:
                    s["design_override"] = styled
        else:
            design.update(styled)
            spec["design"] = design
        daemon_payload["op"] = "apply_style"
        daemon_payload["slide_indices"] = indices or [s["slide_index"] for s in slides]

    elif action == "add_slides":
        new_slides = _generate_new_slides_with_ollama(instruction, spec, intent.get("count", 1))
        slides.extend(new_slides)
        spec["slides"] = slides
        daemon_payload["op"] = "add_slides"
        daemon_payload["new_slides"] = new_slides

    elif action == "delete_slides" and indices:
        keep = [s for s in slides if s["slide_index"] not in indices or s["slide_index"] == 1]
        for new_i, s in enumerate(keep, start=1):
            s["slide_index"] = new_i
        spec["slides"] = keep
        daemon_payload["op"] = "delete_slides"
        daemon_payload["slide_indices"] = indices

    elif action == "modify_chart":
        chart_indices = indices or [s["slide_index"] for s in slides if s.get("chart")][:1]
        if not chart_indices:
            raise ValueError("No chart slide found to modify.")
        updated = _rewrite_slides_with_ollama(instruction, spec, chart_indices)
        u_map = {int(u["slide_index"]): u for u in updated}
        spec["slides"] = [u_map.get(int(s["slide_index"]), s) for s in slides]
        daemon_payload["op"] = "modify_chart"
        daemon_payload["slide_indices"] = chart_indices

    else:
        # redesign_slides or condense_text
        target_indices = indices or [s["slide_index"] for s in slides]
        updated = _rewrite_slides_with_ollama(instruction, spec, target_indices)
        u_map = {int(u["slide_index"]): u for u in updated}
        spec["slides"] = [u_map.get(int(s["slide_index"]), s) for s in slides]
        daemon_payload["op"] = "replace_slides"
        daemon_payload["slide_indices"] = target_indices

    daemon_payload["deck_spec"] = spec
    if PPT_MCP_PYTHON.exists() and spec.get("render_engine", "powerpoint_mcp") != "python_pptx":
        mcp_res = ppt_mcp_manager.send_command({"action": "edit_deck", "payload": daemon_payload}, timeout=300.0)
        if not mcp_res.get("ok"):
            raise PowerPointMCPError(mcp_res.get("error", "PowerPoint live edit failed."))
    else:
        render_res = generate_pitch_desk(spec, mode="python_pptx", filename=str(active_pptx))
        mcp_res = {"ok": True, "render_engine": "python_pptx", "filepath": render_res.get("filepath")}

    p.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    snap = snapshot_version(run_dir, spec, active_pptx, active_pdf, note=note[:80])
    manifest_after = list_versions(run_dir)

    return {
        "action": action,
        "note": note,
        "version": snap["version"],
        "title": spec.get("title"),
        "subtitle": spec.get("subtitle"),
        "brief": spec.get("brief"),
        "design": spec.get("design"),
        "slides": spec.get("slides", []),
        "slide_count": len(spec.get("slides", [])),
        "filepath": str(active_pptx),
        "download_url": _make_download_url(active_pptx),
        "pdf_filepath": str(active_pdf) if active_pdf.exists() else None,
        "pdf_download_url": _make_download_url(active_pdf) if active_pdf.exists() else None,
        "spec_path": str(p),
        "run_dir": str(run_dir),
        "versions": manifest_after,
        "mcp_verification": mcp_res,
    }
