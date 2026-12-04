"""Persistent MCP stdio host running inside .venv_ppt_mcp.

Maintains ONE long-lived ppt-mcp subprocess and ONE connected ClientSession
for the entire lifetime of the VBI application instance. Supports both initial
deck creation and targeted live PowerPoint editing.
"""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from presentations.ppt_mcp_runner import (
    PPT_MCP_BIN,
    _add_content_slide,
    _add_cover_slide,
    call_ppt,
)


async def _finalize_and_verify(s: ClientSession, out_pptx: str, out_pdf: str) -> Dict[str, Any]:
    layout_qc_before: Dict[str, Any] = {}
    layout_qc_after: Dict[str, Any] = {}
    typo_qc: Dict[str, Any] = {}
    repairs_attempted: List[str] = []

    try:
        layout_qc_before = await call_ppt(s, "ppt_check_layout", {})
    except Exception as exc:
        layout_qc_before = {"error": str(exc)}

    # Attempt automatic layout repair for any off-slide or overlapping shapes
    for iss in (layout_qc_before.get("issues") or [])[:6]:
        s_idx = iss.get("slide_index")
        sh_name = iss.get("shape_name") or iss.get("shape")
        kind = str(iss.get("type") or iss.get("issue") or "").lower()
        if s_idx and sh_name and ("off" in kind or "overflow" in kind or "overlap" in kind):
            try:
                await call_ppt(s, "ppt_update_shape", {
                    "slide_index": int(s_idx),
                    "shape_name": str(sh_name),
                    "dheight": -14,
                    "dtop": -4,
                })
                repairs_attempted.append(f"Slide {s_idx} {sh_name}: nudged/resized to resolve {kind}")
            except Exception:
                pass

    try:
        typo_qc = await call_ppt(s, "ppt_check_typography", {"fix": True})
    except Exception as exc:
        typo_qc = {"error": str(exc)}

    if repairs_attempted:
        try:
            layout_qc_after = await call_ppt(s, "ppt_check_layout", {})
        except Exception as exc:
            layout_qc_after = {"error": str(exc)}
    else:
        layout_qc_after = layout_qc_before

    await call_ppt(s, "ppt_save_presentation_as", {"file_path": out_pptx})
    await call_ppt(s, "ppt_export_pdf", {"file_path": out_pdf})

    previews_dir = Path(out_pptx).parent / "previews"
    previews_dir.mkdir(parents=True, exist_ok=True)
    exported_pngs: List[str] = []
    try:
        await call_ppt(s, "ppt_export_images", {"output_dir": str(previews_dir), "format": "png"})
        exported_pngs = sorted(str(p) for p in previews_dir.rglob("*.png") if p.stat().st_size > 1000)
    except Exception:
        exported_pngs = []

    saved_slides = await call_ppt(s, "ppt_list_slides", {})
    await call_ppt(s, "ppt_close_presentation", {"save_changes": False, "keep_powerpoint_open": True})
    await call_ppt(s, "ppt_open_presentation", {"file_path": out_pptx, "with_window": True})
    reopened_slides = await call_ppt(s, "ppt_list_slides", {})

    return {
        "ok": True,
        "layout_qc": layout_qc_after,
        "layout_issues_before": layout_qc_before.get("total", 0),
        "layout_issues_after": layout_qc_after.get("total", 0),
        "repairs_attempted": repairs_attempted,
        "typography_qc": typo_qc,
        "previews_dir": str(previews_dir),
        "rendered_png_count": len(exported_pngs),
        "saved_slides": saved_slides,
        "reopened_slides": reopened_slides,
    }


async def _focus_exact_presentation(s: ClientSession, pptx_path: str) -> str:
    """Locate, open/activate, bring to front, and verify the exact PowerPoint presentation before editing."""
    target = Path(pptx_path).resolve()
    if not target.is_file():
        raise FileNotFoundError(f"Target PowerPoint file does not exist: {target}")
    target_name = target.name

    await call_ppt(s, "ppt_connect", {"visible": True})
    listed = await call_ppt(s, "ppt_list_presentations", {})
    open_list = listed.get("presentations") or []

    matched_name = None
    for pres in open_list:
        pname = str(pres.get("name") or "")
        ppath = str(pres.get("full_name") or pres.get("path") or "")
        if ppath and Path(ppath).resolve() == target:
            matched_name = pname
            break
        if pname == target_name:
            matched_name = pname
            break

    if not matched_name:
        await call_ppt(s, "ppt_open_presentation", {"file_path": str(target), "with_window": True})
        matched_name = target_name

    await call_ppt(s, "ppt_activate_presentation", {"presentation_name": matched_name})
    # Bring exact window to front on macOS (required by ppt_add_chart)
    subprocess.run(["open", "-a", "/Applications/Microsoft PowerPoint.app", str(target)], check=False)
    subprocess.run([
        "osascript", "-e",
        f'tell application "Microsoft PowerPoint" to activate\n'
        f'tell application "Microsoft PowerPoint"\n'
        f'  repeat with w in document windows\n'
        f'    if name of w contains "{target.stem[:24]}" then\n'
        f'      set index of w to 1\n'
        f'      exit repeat\n'
        f'    end if\n'
        f'  end repeat\n'
        f'end tell'
    ], check=False)
    await asyncio.sleep(0.5)

    win = await call_ppt(s, "ppt_get_active_window", {})
    active_pres = str(win.get("presentation_name") or win.get("caption") or "")
    if target.stem[:20] not in active_pres and target_name not in active_pres:
        raise RuntimeError(
            f"Multi-window targeting check failed: requested '{target_name}', but PowerPoint front window is '{active_pres}'."
        )
    return matched_name


async def _clear_slide_shapes(s: ClientSession, slide_index: int, keep_title_placeholder: bool = False) -> None:
    info = await call_ppt(s, "ppt_list_shapes", {"slide_index": slide_index})
    shapes = info.get("shapes") or []
    # Delete by name in reverse order so indices never interfere
    for sh in reversed(shapes):
        name = sh.get("name")
        if keep_title_placeholder and name and "title" in str(name).lower() and "1" in str(name):
            continue
        if name:
            try:
                await call_ppt(s, "ppt_delete_shape", {"slide_index": slide_index, "shape_name": name})
            except Exception:
                pass


async def _handle_build_deck(s: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
    spec = payload["deck_spec"]
    out_pptx = payload["out_pptx"]
    out_pdf = payload["out_pdf"]
    design = spec.get("design") or {}
    slides = spec.get("slides", [])

    await call_ppt(s, "ppt_connect", {"visible": True})
    pres_res = await call_ppt(s, "ppt_create_presentation", {"preset": "16:9"})
    pres_name = str(pres_res.get("name") or "")
    # Bring Microsoft PowerPoint to front so the newly created presentation is the front window
    subprocess.run(["osascript", "-e", 'tell application "Microsoft PowerPoint" to activate'], check=False)
    await asyncio.sleep(0.6)
    if pres_name:
        try:
            await call_ppt(s, "ppt_activate_presentation", {"presentation_name": pres_name})
        except Exception:
            pass
    try:
        await call_ppt(s, "ppt_set_window_state", {"window_state": "normal"})
    except Exception:
        pass

    for idx, sl in enumerate(slides, start=1):
        layout_choice = "blank" if (idx == 1 or sl.get("visual_type") == "section_divider") else "title_only"
        await call_ppt(s, "ppt_add_slide", {"layout_name": layout_choice})
        if idx == 1:
            await _add_cover_slide(s, sl, design, spec.get("title", ""), spec.get("subtitle", ""))
        else:
            await _add_content_slide(s, idx, sl, design)
        if sl.get("notes"):
            await call_ppt(s, "ppt_set_slide_notes", {"slide_index": idx, "notes_text": sl["notes"]})

    try:
        await call_ppt(s, "ppt_set_headers_footers", {
            "show_slide_number": True,
            "show_footer": True,
            "footer_text": spec.get("title", "VBI Presentation")[:55],
            "dont_show_on_title": True,
        })
    except Exception:
        pass

    return await _finalize_and_verify(s, out_pptx, out_pdf)


async def _handle_edit_deck(s: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Perform targeted live edits inside an existing PowerPoint presentation."""
    pptx_path = payload["pptx_path"]
    pdf_path = payload["pdf_path"]
    op = payload["op"]
    spec = payload["deck_spec"]
    design = spec.get("design") or {}
    slides: List[Dict[str, Any]] = spec.get("slides", [])

    active_name = await _focus_exact_presentation(s, pptx_path)

    if op == "replace_fonts":
        new_title_font = payload.get("title_font", design.get("title_font", "Helvetica Neue"))
        new_body_font = payload.get("body_font", design.get("body_font", "Helvetica Neue"))
        used = await call_ppt(s, "ppt_list_fonts", {})
        font_list = used.get("fonts") or []
        for fobj in font_list:
            old_name = fobj.get("name") if isinstance(fobj, dict) else str(fobj)
            if old_name and old_name not in (new_title_font, new_body_font):
                try:
                    await call_ppt(s, "ppt_replace_font", {"old_font": old_name, "new_font": new_body_font})
                except Exception:
                    pass
        # Also ensure slide 1 title uses title_font if different
        if new_title_font != new_body_font:
            shapes = (await call_ppt(s, "ppt_list_shapes", {"slide_index": 1})).get("shapes") or []
            for sh in shapes:
                if sh.get("name") and sh.get("text"):
                    try:
                        await call_ppt(s, "ppt_format_text", {
                            "slide_index": 1,
                            "shape_name_or_index": sh["name"],
                            "font_name": new_title_font,
                        })
                        break
                    except Exception:
                        pass

    elif op in ("replace_slides", "change_palette", "apply_style", "modify_chart"):
        target_indices: List[int] = payload.get("slide_indices") or [s_obj["slide_index"] for s_obj in slides]
        by_idx = {int(s_obj["slide_index"]): s_obj for s_obj in slides}
        for idx in target_indices:
            sl = by_idx.get(int(idx))
            if not sl:
                continue
            sl_design = sl.get("design_override") or design
            keep_ph = int(idx) > 1 and sl.get("visual_type") != "section_divider"
            await _clear_slide_shapes(s, int(idx), keep_title_placeholder=keep_ph)
            try:
                await call_ppt(s, "ppt_goto_slide", {"slide_index": int(idx)})
            except Exception:
                pass
            if int(idx) == 1:
                await _add_cover_slide(s, sl, sl_design, spec.get("title", ""), spec.get("subtitle", ""))
            else:
                await _add_content_slide(s, int(idx), sl, sl_design)
            if sl.get("notes"):
                await call_ppt(s, "ppt_set_slide_notes", {"slide_index": int(idx), "notes_text": sl["notes"]})

    elif op == "add_slides":
        new_slides: List[Dict[str, Any]] = payload.get("new_slides") or []
        for sl in new_slides:
            idx = int(sl["slide_index"])
            await call_ppt(s, "ppt_add_slide", {"layout_name": "title_only"})
            sl_design = sl.get("design_override") or design
            await _add_content_slide(s, idx, sl, sl_design)
            if sl.get("notes"):
                await call_ppt(s, "ppt_set_slide_notes", {"slide_index": idx, "notes_text": sl["notes"]})

    elif op == "delete_slides":
        for idx in sorted(payload.get("slide_indices") or [], reverse=True):
            if int(idx) > 1:
                await call_ppt(s, "ppt_delete_slide", {"slide_index": int(idx)})

    res = await _finalize_and_verify(s, pptx_path, pdf_path)
    res["targeted_presentation"] = active_name
    return res


async def daemon_loop() -> None:
    off_env = dict(os.environ)
    off_env.update({"PYTHONUNBUFFERED": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
    params = StdioServerParameters(command=str(PPT_MCP_BIN), args=[], env=off_env)

    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            sys.stdout.write(json.dumps({
                "ready": True,
                "tools_count": len(tools.tools),
                "tools": [t.name for t in tools.tools],
            }) + "\n")
            sys.stdout.flush()

            loop = asyncio.get_running_loop()
            while True:
                line = await loop.run_in_executor(None, sys.stdin.readline)
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    cmd = json.loads(line)
                    action = cmd.get("action")
                    if action == "shutdown":
                        sys.stdout.write(json.dumps({"ok": True, "shutdown": True}) + "\n")
                        sys.stdout.flush()
                        break
                    if action == "ping":
                        listed = await s.list_tools()
                        sys.stdout.write(json.dumps({"ok": True, "tools_count": len(listed.tools)}) + "\n")
                        sys.stdout.flush()
                    elif action == "build_deck":
                        res = await _handle_build_deck(s, cmd["payload"])
                        sys.stdout.write(json.dumps(res) + "\n")
                        sys.stdout.flush()
                    elif action == "edit_deck":
                        res = await _handle_edit_deck(s, cmd["payload"])
                        sys.stdout.write(json.dumps(res) + "\n")
                        sys.stdout.flush()
                    elif action == "open_presentation":
                        await call_ppt(s, "ppt_connect", {"visible": True})
                        await call_ppt(s, "ppt_open_presentation", {"file_path": cmd["file_path"], "with_window": True})
                        try:
                            await call_ppt(s, "ppt_activate_presentation", {"presentation_name": Path(cmd["file_path"]).name})
                        except Exception:
                            pass
                        listed = await call_ppt(s, "ppt_list_slides", {})
                        sys.stdout.write(json.dumps({"ok": True, "reopened_slides": listed}) + "\n")
                        sys.stdout.flush()
                    elif action == "close_all":
                        subprocess.run(["osascript", "-e", 'tell application "Microsoft PowerPoint" to close every document window saving no'], check=False)
                        sys.stdout.write(json.dumps({"ok": True}) + "\n")
                        sys.stdout.flush()
                    else:
                        sys.stdout.write(json.dumps({"ok": False, "error": f"Unknown action: {action}"}) + "\n")
                        sys.stdout.flush()
                except Exception as exc:
                    sys.stdout.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
                    sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(daemon_loop())
