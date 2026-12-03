"""Microsoft PowerPoint MCP (ykuwai/ppt-mcp) integration for Pitch Desk only."""
import json
import os
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from core.config import settings
from core.database import db
from presentations.generator import export_to_pdf
from presentations.slide_engine import render_themed_pptx


PPT_MCP_PYTHON = settings.BASE_DIR / ".venv_ppt_mcp" / "bin" / "python"
PPT_MCP_BIN = settings.BASE_DIR / ".venv_ppt_mcp" / "bin" / "ppt-mcp"


class PowerPointMCPError(RuntimeError):
    """Raised when Microsoft PowerPoint or ppt-mcp cannot execute (never silently falls back)."""


def find_powerpoint_app() -> Optional[Path]:
    for candidate in (
        Path("/Applications/Microsoft PowerPoint.app"),
        Path.home() / "Applications" / "Microsoft PowerPoint.app",
    ):
        if candidate.exists():
            return candidate
    return None


def probe_ppt_mcp_status() -> Dict[str, Any]:
    """Check PowerPoint desktop app, isolated ppt-mcp server, and macOS Automation status."""
    pp_app = find_powerpoint_app()
    mcp_bin_ok = PPT_MCP_BIN.exists() and PPT_MCP_PYTHON.exists()
    mcp_tools_count = 0
    mcp_error = None

    if mcp_bin_ok:
        probe_code = (
            "import asyncio, json\n"
            "from mcp import ClientSession, StdioServerParameters\n"
            "from mcp.client.stdio import stdio_client\n"
            "async def main():\n"
            "    off_env = dict(__import__('os').environ)\n"
        "    off_env.update({'PYTHONUNBUFFERED': '1', 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'})\n"
        f"    params = StdioServerParameters(command={str(PPT_MCP_BIN)!r}, args=[], env=off_env)\n"
            "    async with stdio_client(params) as (r, w):\n"
            "        async with ClientSession(r, w) as s:\n"
            "            await s.initialize()\n"
            "            tools = await s.list_tools()\n"
            "            print(json.dumps({'count': len(tools.tools)}))\n"
            "asyncio.run(main())\n"
        )
        try:
            proc = subprocess.run(
                [str(PPT_MCP_PYTHON), "-c", probe_code],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout.strip().splitlines()[-1])
                mcp_tools_count = int(data.get("count", 0))
            else:
                mcp_error = proc.stderr.strip()[-300:] or "MCP stdio handshake failed"
        except Exception as exc:
            mcp_error = str(exc)

    return {
        "powerpoint_installed": pp_app is not None,
        "powerpoint_path": str(pp_app) if pp_app else None,
        "mcp_installed": mcp_bin_ok,
        "mcp_connected": mcp_tools_count > 0,
        "mcp_tools_count": mcp_tools_count,
        "mcp_error": mcp_error,
        "antigravity_mcp_config": str(Path.home() / ".gemini" / "antigravity" / "mcp_config.json"),
        "permission_note": (
            "macOS Automation permission (System Settings -> Privacy & Security -> Automation) "
            "is required for Terminal/Python to control Microsoft PowerPoint."
        ),
    }


def _resolve_output_pptx(filename: Optional[str]) -> Path:
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    if not filename:
        return (settings.OUTPUTS_DIR / f"ppt_mcp_deck_{uuid.uuid4().hex[:6]}.pptx").resolve()
    raw = Path(filename)
    if raw.is_absolute():
        target = raw
    elif str(raw).startswith("outputs/"):
        target = settings.BASE_DIR / raw
    else:
        target = settings.OUTPUTS_DIR / raw
    if target.suffix.lower() != ".pptx":
        target = target.with_suffix(".pptx")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target.resolve()


def _make_download_url(filepath: Path) -> str:
    return f"/api/outputs/download?path={quote(str(filepath.resolve()), safe='')}"


def generate_via_powerpoint_mcp(
    deck_spec: Dict[str, Any],
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Create, populate, save, and export PDF inside the real Microsoft PowerPoint desktop app via ppt-mcp."""
    status = probe_ppt_mcp_status()
    if not status["powerpoint_installed"]:
        raise PowerPointMCPError(
            "Microsoft PowerPoint.app is not installed on this Mac (/Applications/Microsoft PowerPoint.app missing). "
            "Install Microsoft PowerPoint for Mac or explicitly select the 'Offline Fallback (python-pptx)' mode."
        )
    if not status["mcp_connected"]:
        raise PowerPointMCPError(
            f"ppt-mcp server could not connect: {status.get('mcp_error') or 'unknown error'}."
        )

    out_pptx = _resolve_output_pptx(filename)
    out_pdf = out_pptx.with_suffix(".pdf")

    runner = (
        "import asyncio, json, sys\n"
        "from mcp import ClientSession, StdioServerParameters\n"
        "from mcp.client.stdio import stdio_client\n"
        "spec = json.loads(sys.stdin.read())\n"
        "async def call_ppt(s, tool, params=None):\n"
        "    res = await s.call_tool('ppt_run', {'tool': tool, 'params': params or {}})\n"
        "    txt = res.content[0].text if res.content else '{}'\n"
        "    data = json.loads(txt) if txt.strip().startswith('{') else {'raw': txt}\n"
        "    if isinstance(data, dict) and data.get('error'):\n"
        "        raise RuntimeError(f\"{tool} failed: {data['error']}\")\n"
        "    return data\n"
        "async def run():\n"
        "    off_env = dict(__import__('os').environ)\n"
        "    off_env.update({'PYTHONUNBUFFERED': '1', 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'})\n"
        f"    params = StdioServerParameters(command={str(PPT_MCP_BIN)!r}, args=[], env=off_env)\n"
        "    async with stdio_client(params) as (r, w):\n"
        "        async with ClientSession(r, w) as s:\n"
        "            await s.initialize()\n"
        "            await call_ppt(s, 'ppt_connect', {'visible': True})\n"
        "            await call_ppt(s, 'ppt_create_presentation', {'preset': '16:9'})\n"
        "            slides = spec.get('slides', [])\n"
        "            for idx, sl in enumerate(slides, start=1):\n"
        "                await call_ppt(s, 'ppt_add_slide', {'layout_name': 'blank'})\n"
        "                await call_ppt(s, 'ppt_add_shape', {'slide_index': idx, 'shape_type': 'rectangle', 'left': 0, 'top': 0, 'width': 960, 'height': 540, 'fill_color': '#0B0F19', 'line_visible': False})\n"
        "                if idx == 1:\n"
        "                    await call_ppt(s, 'ppt_add_shape', {'slide_index': 1, 'shape_type': 'rectangle', 'left': 48, 'top': 130, 'width': 10, 'height': 260, 'fill_color': '#10B981', 'line_visible': False})\n"
        "                    await call_ppt(s, 'ppt_add_textbox', {'slide_index': 1, 'left': 80, 'top': 140, 'width': 820, 'height': 120, 'text': sl.get('title', spec.get('title', '')), 'font_name': 'Helvetica Neue', 'font_size': 36, 'bold': True, 'font_color': '#F8FAFC'})\n"
        "                    sub = sl.get('subtitle') or spec.get('subtitle', '')\n"
        "                    if sub:\n"
        "                        await call_ppt(s, 'ppt_add_textbox', {'slide_index': 1, 'left': 80, 'top': 275, 'width': 820, 'height': 80, 'text': sub, 'font_name': 'Helvetica Neue', 'font_size': 18, 'font_color': '#94A3B8'})\n"
        "                else:\n"
        "                    await call_ppt(s, 'ppt_add_textbox', {'slide_index': idx, 'left': 48, 'top': 28, 'width': 864, 'height': 50, 'text': sl.get('title', ''), 'font_name': 'Helvetica Neue', 'font_size': 24, 'bold': True, 'font_color': '#F8FAFC'})\n"
        "                    await call_ppt(s, 'ppt_add_shape', {'slide_index': idx, 'shape_type': 'rectangle', 'left': 48, 'top': 84, 'width': 864, 'height': 3, 'fill_color': '#10B981', 'line_visible': False})\n"
        "                    has_chart = bool(sl.get('chart'))\n"
        "                    card_w = 420 if has_chart else 864\n"
        "                    await call_ppt(s, 'ppt_add_shape', {'slide_index': idx, 'shape_type': 'rounded_rectangle', 'left': 48, 'top': 108, 'width': card_w, 'height': 370, 'fill_color': '#111827', 'line_visible': True, 'line_color': '#10B981'})\n"
        "                    body = '\\n'.join('- ' + str(b) for b in sl.get('bullets', []))\n"
        "                    await call_ppt(s, 'ppt_add_textbox', {'slide_index': idx, 'left': 68, 'top': 128, 'width': card_w - 40, 'height': 330, 'text': body, 'font_name': 'Helvetica Neue', 'font_size': 15, 'font_color': '#E2E8F0'})\n"
        "                    if has_chart:\n"
        "                        await call_ppt(s, 'ppt_add_chart', {'slide_index': idx, 'chart_type': 'column', 'left': 492, 'top': 108, 'width': 420, 'height': 370})\n"
        "                if sl.get('notes'):\n"
        "                    await call_ppt(s, 'ppt_set_slide_notes', {'slide_index': idx, 'notes_text': sl['notes']})\n"
        f"            await call_ppt(s, 'ppt_save_presentation_as', {{'file_path': {str(out_pptx)!r}}})\n"
        f"            await call_ppt(s, 'ppt_export_pdf', {{'file_path': {str(out_pdf)!r}}})\n"
        "            slides_info = await call_ppt(s, 'ppt_list_slides', {})\n"
        "            await call_ppt(s, 'ppt_close_presentation', {'save_changes': False, 'keep_powerpoint_open': True})\n"
        f"            await call_ppt(s, 'ppt_open_presentation', {{'file_path': {str(out_pptx)!r}, 'with_window': True}})\n"
        "            reopened_info = await call_ppt(s, 'ppt_list_slides', {})\n"
        "            print(json.dumps({'ok': True, 'saved_slides': slides_info, 'reopened_slides': reopened_info}))\n"
        "asyncio.run(run())\n"
    )
    proc = subprocess.run(
        [str(PPT_MCP_PYTHON), "-c", runner],
        input=json.dumps(deck_spec),
        capture_output=True,
        text=True,
        timeout=240,
    )
    if proc.returncode != 0:
        raise PowerPointMCPError(
            f"PowerPoint MCP execution failed (check macOS Automation permissions): {proc.stderr[-600:] or proc.stdout[-400:]}"
        )

    if not out_pptx.exists() or out_pptx.stat().st_size == 0:
        raise PowerPointMCPError(f"PowerPoint reported save success, but PPTX file is missing or empty: {out_pptx}")

    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=deck_spec.get("title", out_pptx.stem),
        file_type="pptx",
        module="powerpoint_mcp",
        filepath=str(out_pptx),
        size_bytes=out_pptx.stat().st_size,
        validated=True,
    )
    pdf_ready = out_pdf.exists() and out_pdf.stat().st_size > 0
    if pdf_ready:
        db.register_generated_file(
            file_id=str(uuid.uuid4()),
            title=out_pdf.stem,
            file_type="pdf",
            module="powerpoint_mcp",
            filepath=str(out_pdf),
            size_bytes=out_pdf.stat().st_size,
            validated=True,
        )

    result_meta = {}
    try:
        result_meta = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        pass

    return {
        "engine": "powerpoint_mcp",
        "filepath": str(out_pptx),
        "download_url": _make_download_url(out_pptx),
        "size_bytes": out_pptx.stat().st_size,
        "pdf_filepath": str(out_pdf) if pdf_ready else None,
        "pdf_download_url": _make_download_url(out_pdf) if pdf_ready else None,
        "slide_count": len(deck_spec.get("slides", [])),
        "mcp_verification": result_meta,
    }


def generate_pitch_desk(
    deck_spec: Dict[str, Any],
    mode: str = "powerpoint_mcp",
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Explicit Pitch Desk router: never silently falls back to python-pptx when powerpoint_mcp is requested."""
    if mode == "powerpoint_mcp":
        return generate_via_powerpoint_mcp(deck_spec, filename=filename)
    if mode == "python_pptx":
        res = render_themed_pptx(deck_spec, filename=filename)
        pptx_p = Path(res["filepath"]).resolve()
        if not pptx_p.exists() or pptx_p.stat().st_size == 0:
            raise RuntimeError(f"python-pptx failed to produce output file: {pptx_p}")
        pdf = export_to_pdf(pptx_p)
        pdf_p = Path(pdf["filepath"]).resolve()
        res["engine"] = "python_pptx"
        res["filepath"] = str(pptx_p)
        res["download_url"] = _make_download_url(pptx_p)
        res["pdf_filepath"] = str(pdf_p) if pdf_p.exists() and pdf_p.stat().st_size > 0 else None
        res["pdf_download_url"] = _make_download_url(pdf_p) if res["pdf_filepath"] else None
        return res
    raise ValueError(f"Unsupported Pitch Desk mode '{mode}'. Use 'powerpoint_mcp' or 'python_pptx'.")
