"""Persistent MCP stdio host running inside .venv_ppt_mcp.

Maintains ONE long-lived ppt-mcp subprocess and ONE connected ClientSession
for the entire lifetime of the VBI application instance.
"""
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Ensure project root is importable for reusing slide builder helpers
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from presentations.ppt_mcp_runner import (
    PPT_MCP_BIN,
    _add_content_slide,
    _add_cover_slide,
    call_ppt,
)


async def _handle_build_deck(s: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
    spec = payload["deck_spec"]
    out_pptx = payload["out_pptx"]
    out_pdf = payload["out_pdf"]
    design = spec.get("design") or {}
    slides = spec.get("slides", [])

    await call_ppt(s, "ppt_connect", {"visible": True})
    await call_ppt(s, "ppt_create_presentation", {"preset": "16:9"})

    for idx, sl in enumerate(slides, start=1):
        await call_ppt(s, "ppt_add_slide", {"layout_name": "blank"})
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

    layout_qc: Dict[str, Any] = {}
    typo_qc: Dict[str, Any] = {}
    try:
        layout_qc = await call_ppt(s, "ppt_check_layout", {})
    except Exception as exc:
        layout_qc = {"error": str(exc)}
    try:
        typo_qc = await call_ppt(s, "ppt_check_typography", {"fix": True})
    except Exception as exc:
        typo_qc = {"error": str(exc)}

    await call_ppt(s, "ppt_save_presentation_as", {"file_path": out_pptx})
    await call_ppt(s, "ppt_export_pdf", {"file_path": out_pdf})
    saved_slides = await call_ppt(s, "ppt_list_slides", {})
    await call_ppt(s, "ppt_close_presentation", {"save_changes": False, "keep_powerpoint_open": True})
    await call_ppt(s, "ppt_open_presentation", {"file_path": out_pptx, "with_window": True})
    reopened_slides = await call_ppt(s, "ppt_list_slides", {})

    return {
        "ok": True,
        "layout_qc": layout_qc,
        "typography_qc": typo_qc,
        "saved_slides": saved_slides,
        "reopened_slides": reopened_slides,
    }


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
                    elif action == "open_presentation":
                        res = await call_ppt(s, "ppt_open_presentation", {"file_path": cmd["file_path"], "with_window": True})
                        sys.stdout.write(json.dumps({"ok": True, "result": res}) + "\n")
                        sys.stdout.flush()
                    else:
                        sys.stdout.write(json.dumps({"ok": False, "error": f"Unknown action: {action}"}) + "\n")
                        sys.stdout.flush()
                except Exception as exc:
                    sys.stdout.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
                    sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(daemon_loop())
