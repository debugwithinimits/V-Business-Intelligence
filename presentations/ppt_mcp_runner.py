"""Isolated stdio MCP runner executed inside .venv_ppt_mcp to drive Microsoft PowerPoint."""
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PPT_MCP_BIN = Path(__file__).resolve().parent.parent / ".venv_ppt_mcp" / "bin" / "ppt-mcp"


async def call_ppt(session: ClientSession, tool: str, params: Dict[str, Any] | None = None) -> Dict[str, Any]:
    res = await session.call_tool("ppt_run", {"tool": tool, "params": params or {}})
    txt = res.content[0].text if res.content else "{}"
    data = json.loads(txt) if txt.strip().startswith("{") else {"raw": txt}
    if isinstance(data, dict) and data.get("error"):
        raise RuntimeError(f"{tool} failed: {data['error']}")
    return data


async def _add_cover_slide(s: ClientSession, sl: Dict[str, Any], design: Dict[str, Any], deck_title: str, deck_sub: str) -> None:
    bg = design.get("bg_hex", "#0B0F19")
    surf = design.get("surface_hex", "#111827")
    prim = design.get("primary_hex", "#10B981")
    acc = design.get("accent_hex", "#F59E0B")
    fg = design.get("text_hex", "#F8FAFC")
    muted = design.get("muted_hex", "#94A3B8")
    tfont = design.get("title_font", "Helvetica Neue")
    bfont = design.get("body_font", "Helvetica Neue")
    cover_style = design.get("cover_style", "left_bar")

    await call_ppt(s, "ppt_set_slide_background", {"slide_index": 1, "fill_type": "solid", "color": bg})

    if cover_style == "split_hero":
        await call_ppt(s, "ppt_add_shape", {"slide_index": 1, "shape_type": "rectangle", "left": 620, "top": 0, "width": 340, "height": 540, "fill_color": prim, "line_visible": False})
        await call_ppt(s, "ppt_add_shape", {"slide_index": 1, "shape_type": "rounded_rectangle", "left": 650, "top": 150, "width": 280, "height": 240, "fill_color": surf, "line_visible": False, "corner_radius": 0.08})
        await call_ppt(s, "ppt_add_textbox", {"slide_index": 1, "left": 670, "top": 175, "width": 240, "height": 190, "text": "\n\n".join(f"• {b}" for b in sl.get("bullets", [])[:3]) or "Executive Briefing", "font_name": bfont, "font_size": 14, "font_color": fg})
        title_w = 520
        title_left = 54
    elif cover_style == "top_banner":
        await call_ppt(s, "ppt_add_shape", {"slide_index": 1, "shape_type": "rectangle", "left": 0, "top": 0, "width": 960, "height": 18, "fill_color": prim, "line_visible": False})
        await call_ppt(s, "ppt_add_shape", {"slide_index": 1, "shape_type": "rectangle", "left": 0, "top": 18, "width": 960, "height": 5, "fill_color": acc, "line_visible": False})
        title_w = 840
        title_left = 60
    elif cover_style == "centered_minimal":
        await call_ppt(s, "ppt_add_shape", {"slide_index": 1, "shape_type": "rectangle", "left": 380, "top": 120, "width": 200, "height": 4, "fill_color": prim, "line_visible": False})
        title_w = 780
        title_left = 90
    else:
        await call_ppt(s, "ppt_add_shape", {"slide_index": 1, "shape_type": "rectangle", "left": 48, "top": 125, "width": 10, "height": 270, "fill_color": prim, "line_visible": False})
        await call_ppt(s, "ppt_add_shape", {"slide_index": 1, "shape_type": "rectangle", "left": 48, "top": 405, "width": 160, "height": 4, "fill_color": acc, "line_visible": False})
        title_w = 810
        title_left = 82

    align = "center" if cover_style == "centered_minimal" else "left"
    await call_ppt(s, "ppt_add_textbox", {
        "slide_index": 1, "left": title_left, "top": 145, "width": title_w, "height": 150,
        "text": sl.get("title") or deck_title, "font_name": tfont, "font_size": 34, "bold": True, "font_color": fg, "align": align,
    })
    sub = sl.get("subtitle") or deck_sub
    if sub:
        await call_ppt(s, "ppt_add_textbox", {
            "slide_index": 1, "left": title_left, "top": 305, "width": title_w, "height": 75,
            "text": sub, "font_name": bfont, "font_size": 17, "font_color": muted, "align": align,
        })


async def _add_content_slide(s: ClientSession, idx: int, sl: Dict[str, Any], design: Dict[str, Any]) -> None:
    bg = design.get("bg_hex", "#0B0F19")
    surf = design.get("surface_hex", "#111827")
    prim = design.get("primary_hex", "#10B981")
    acc = design.get("accent_hex", "#F59E0B")
    fg = design.get("text_hex", "#F8FAFC")
    muted = design.get("muted_hex", "#94A3B8")
    tfont = design.get("title_font", "Helvetica Neue")
    bfont = design.get("body_font", "Helvetica Neue")

    vtype = sl.get("visual_type", "two_column_cards")
    bullets = [str(b) for b in (sl.get("bullets") or []) if str(b).strip()]
    chart = sl.get("chart")
    table = sl.get("table")
    kpis = sl.get("kpis") or []
    dsteps = sl.get("diagram_steps") or []

    # Section divider slide composition
    if vtype == "section_divider":
        await call_ppt(s, "ppt_set_slide_background", {"slide_index": idx, "fill_type": "solid", "color": prim})
        await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rectangle", "left": 0, "top": 0, "width": 26, "height": 540, "fill_color": acc, "line_visible": False})
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 80, "top": 180, "width": 800, "height": 110, "text": sl.get("title", f"Section {idx}"), "font_name": tfont, "font_size": 34, "bold": True, "font_color": "#FFFFFF"})
        if sl.get("subtitle"):
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 80, "top": 300, "width": 760, "height": 60, "text": sl["subtitle"][:140], "font_name": bfont, "font_size": 17, "font_color": "#E2E8F0"})
        return

    await call_ppt(s, "ppt_set_slide_background", {"slide_index": idx, "fill_type": "solid", "color": bg})
    # Use native Title placeholder when slide uses Title Only layout (accessibility + outline support)
    title_text = sl.get("title", f"Slide {idx}")
    used_placeholder = False
    try:
        ph = await call_ppt(s, "ppt_list_placeholders", {"slide_index": idx})
        for p in ph.get("placeholders") or []:
            if p.get("type") == 1 or "title" in str(p.get("name", "")).lower():
                pname = p["name"]
                await call_ppt(s, "ppt_set_text", {"slide_index": idx, "shape_name_or_index": pname, "text": title_text})
                await call_ppt(s, "ppt_update_shape", {"slide_index": idx, "shape_name": pname, "left": 48, "top": 18, "width": 864, "height": 54})
                await call_ppt(s, "ppt_format_text", {"slide_index": idx, "shape_name_or_index": pname, "font_name": tfont, "font_size": 22, "bold": True, "color": fg})
                used_placeholder = True
                break
    except Exception:
        used_placeholder = False
    if not used_placeholder:
        await call_ppt(s, "ppt_add_textbox", {
            "slide_index": idx, "left": 48, "top": 22, "width": 864, "height": 50,
            "text": title_text, "font_name": tfont, "font_size": 22, "bold": True, "font_color": fg,
        })
    await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rectangle", "left": 48, "top": 76, "width": 864, "height": 3, "fill_color": prim, "line_visible": False})

    sub = sl.get("subtitle", "")
    if sub:
        await call_ppt(s, "ppt_add_textbox", {
            "slide_index": idx, "left": 48, "top": 83, "width": 864, "height": 26,
            "text": sub[:120], "font_name": bfont, "font_size": 12, "italic": True, "font_color": muted,
        })

    body_top = 114
    body_h = 376

    # Big-Number Hero Metric composition
    if vtype == "big_number" and kpis:
        hero = kpis[0]
        await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 48, "top": body_top, "width": 340, "height": body_h, "fill_color": surf, "line_visible": True, "line_color": prim, "line_weight": 1.5, "corner_radius": 0.06})
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 70, "top": body_top + 70, "width": 296, "height": 90, "text": str(hero.get("value", "—")), "font_name": tfont, "font_size": 46, "bold": True, "font_color": prim, "align": "center"})
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 70, "top": body_top + 170, "width": 296, "height": 60, "text": str(hero.get("label", "")), "font_name": bfont, "font_size": 15, "font_color": muted, "align": "center"})
        await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 410, "top": body_top, "width": 502, "height": body_h, "fill_color": surf, "line_visible": True, "line_color": acc, "line_weight": 1.0, "corner_radius": 0.06})
        txt = "\n\n".join(f"• {b}" for b in bullets[:4]) or "• Core insight"
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 434, "top": body_top + 28, "width": 454, "height": body_h - 56, "text": txt, "font_name": bfont, "font_size": 16, "font_color": fg})
        return

    # Optional KPI strip across top if present
    if kpis and isinstance(kpis, list) and len(kpis) >= 2 and not chart and not table:
        n_k = min(3, len(kpis))
        card_w = (864 - (n_k - 1) * 18) / n_k
        for k_i, kp in enumerate(kpis[:3]):
            kx = 48 + k_i * (card_w + 18)
            await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": kx, "top": body_top, "width": card_w, "height": 95, "fill_color": surf, "line_visible": True, "line_color": prim, "line_weight": 1.2, "corner_radius": 0.06})
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": kx + 14, "top": body_top + 10, "width": card_w - 28, "height": 38, "text": str(kp.get("value", "-")), "font_name": tfont, "font_size": 22, "bold": True, "font_color": prim})
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": kx + 14, "top": body_top + 52, "width": card_w - 28, "height": 32, "text": str(kp.get("label", "")), "font_name": bfont, "font_size": 11, "font_color": muted})
        body_top += 112
        body_h -= 112

    if chart and isinstance(chart, dict) and chart.get("categories") and chart.get("series"):
        await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 48, "top": body_top, "width": 350, "height": body_h, "fill_color": surf, "line_visible": True, "line_color": prim, "line_weight": 1.0, "corner_radius": 0.05})
        txt = "\n\n".join(f"• {b}" for b in bullets[:4]) or "• Key quantitative insights"
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 66, "top": body_top + 18, "width": 314, "height": body_h - 36, "text": txt, "font_name": bfont, "font_size": 14, "font_color": fg})

        # Place a clean light chart card behind native PowerPoint charts on dark themes so axis/title/legend text is always high-contrast
        if design.get("is_dark", True):
            await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 418, "top": body_top, "width": 494, "height": body_h, "fill_color": "#F8FAFC", "line_visible": True, "line_color": prim, "line_weight": 1.0, "corner_radius": 0.05})
            c_res = await call_ppt(s, "ppt_add_chart", {
                "slide_index": idx,
                "chart_type": chart.get("chart_type", "column"),
                "left": 428, "top": body_top + 10, "width": 474, "height": body_h - 20,
            })
        else:
            c_res = await call_ppt(s, "ppt_add_chart", {
                "slide_index": idx,
                "chart_type": chart.get("chart_type", "column"),
                "left": 418, "top": body_top, "width": 494, "height": body_h,
            })
        c_name = c_res.get("shape_name") or c_res.get("shape_index") or 1
        await call_ppt(s, "ppt_set_chart_data", {
            "slide_index": idx,
            "shape_name_or_index": c_name,
            "categories": chart["categories"],
            "series": chart["series"],
        })
        if chart.get("title"):
            try:
                await call_ppt(s, "ppt_format_chart", {"slide_index": idx, "shape_name_or_index": c_name, "title": chart["title"], "has_legend": True, "legend_position": "bottom"})
            except Exception:
                pass
    elif table and isinstance(table, dict) and table.get("headers") and table.get("rows"):
        headers = table["headers"]
        rows = table["rows"]
        all_rows = [headers] + rows
        t_h = min(250, 40 + len(all_rows) * 36)
        t_res = await call_ppt(s, "ppt_add_table", {
            "slide_index": idx, "rows": len(all_rows), "cols": len(headers),
            "left": 48, "top": body_top, "width": 864, "height": t_h,
        })
        t_name = t_res.get("shape_name") or t_res.get("shape_index") or 1
        await call_ppt(s, "ppt_set_table_data", {"slide_index": idx, "shape_name_or_index": t_name, "data": all_rows})
        if bullets:
            rem_top = body_top + t_h + 14
            rem_h = max(70, 500 - rem_top)
            await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 48, "top": rem_top, "width": 864, "height": rem_h, "fill_color": surf, "line_visible": False, "corner_radius": 0.04})
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 66, "top": rem_top + 10, "width": 828, "height": rem_h - 20, "text": "  |  ".join(bullets[:3]), "font_name": bfont, "font_size": 13, "font_color": fg})
    elif vtype == "pyramid_funnel" and isinstance(dsteps, list) and len(dsteps) >= 2:
        n_tiers = min(4, len(dsteps))
        tier_h = 56
        gap = 10
        for ti, st in enumerate(dsteps[:n_tiers]):
            w = 420 + ti * 130
            lx = 48 + (864 - w) / 2
            ty = body_top + ti * (tier_h + gap)
            await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": lx, "top": ty, "width": w, "height": tier_h, "fill_color": surf, "line_visible": True, "line_color": prim if ti % 2 == 0 else acc, "line_weight": 1.5, "corner_radius": 0.08})
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": lx + 14, "top": ty + 8, "width": w - 28, "height": tier_h - 16, "text": f"{st.get('step', 'Tier')}: {st.get('detail', '')}", "font_name": bfont, "font_size": 13, "bold": True, "font_color": fg, "align": "center", "vertical_anchor": "middle"})
    elif vtype in ("diagram_flow", "timeline_roadmap") and isinstance(dsteps, list) and len(dsteps) >= 2:
        n_s = min(4, len(dsteps))
        step_w = (864 - (n_s - 1) * 24) / n_s
        for si, st in enumerate(dsteps[:4]):
            sx = 48 + si * (step_w + 24)
            await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": sx, "top": body_top, "width": step_w, "height": 200, "fill_color": surf, "line_visible": True, "line_color": prim if si % 2 == 0 else acc, "line_weight": 1.5, "corner_radius": 0.06})
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": sx + 12, "top": body_top + 14, "width": step_w - 24, "height": 42, "text": f"{si+1}. {st.get('step', 'Stage')}", "font_name": tfont, "font_size": 14, "bold": True, "font_color": prim if si % 2 == 0 else acc})
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": sx + 12, "top": body_top + 62, "width": step_w - 24, "height": 124, "text": str(st.get("detail", "")), "font_name": bfont, "font_size": 12, "font_color": fg})
            if si < n_s - 1:
                await call_ppt(s, "ppt_add_line", {"slide_index": idx, "start_x": sx + step_w + 2, "start_y": body_top + 100, "end_x": sx + step_w + 22, "end_y": body_top + 100, "line_color": prim, "line_weight": 2.0})
        if bullets:
            await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 48, "top": body_top + 218, "width": 864, "height": 140, "text": "\n".join(f"• {b}" for b in bullets[:3]), "font_name": bfont, "font_size": 14, "font_color": fg})
    elif len(bullets) >= 4:
        mid = (len(bullets) + 1) // 2
        left_b = "\n\n".join(f"• {b}" for b in bullets[:mid])
        right_b = "\n\n".join(f"• {b}" for b in bullets[mid:])
        await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 48, "top": body_top, "width": 420, "height": body_h, "fill_color": surf, "line_visible": True, "line_color": prim, "line_weight": 1.0, "corner_radius": 0.05})
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 68, "top": body_top + 20, "width": 380, "height": body_h - 40, "text": left_b, "font_name": bfont, "font_size": 15, "font_color": fg})
        await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 492, "top": body_top, "width": 420, "height": body_h, "fill_color": surf, "line_visible": True, "line_color": acc, "line_weight": 1.0, "corner_radius": 0.05})
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 512, "top": body_top + 20, "width": 380, "height": body_h - 40, "text": right_b, "font_name": bfont, "font_size": 15, "font_color": fg})
    elif bullets:
        card_h = max(180, min(body_h, 68 + len(bullets) * 58))
        await call_ppt(s, "ppt_add_shape", {"slide_index": idx, "shape_type": "rounded_rectangle", "left": 48, "top": body_top, "width": 864, "height": card_h, "fill_color": surf, "line_visible": True, "line_color": prim, "line_weight": 1.0, "corner_radius": 0.05})
        body = "\n\n".join(f"• {b}" for b in bullets)
        await call_ppt(s, "ppt_add_textbox", {"slide_index": idx, "left": 70, "top": body_top + 22, "width": 820, "height": card_h - 44, "text": body, "font_name": bfont, "font_size": 16, "font_color": fg})


async def run_deck_build(payload: Dict[str, Any]) -> None:
    spec = payload["deck_spec"]
    out_pptx = payload["out_pptx"]
    out_pdf = payload["out_pdf"]
    design = spec.get("design") or {}
    slides: List[Dict[str, Any]] = spec.get("slides", [])

    off_env = dict(os.environ)
    off_env.update({"PYTHONUNBUFFERED": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
    params = StdioServerParameters(command=str(PPT_MCP_BIN), args=[], env=off_env)

    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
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

            layout_qc = {}
            typo_qc = {}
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

            print(json.dumps({
                "ok": True,
                "layout_qc": layout_qc,
                "typography_qc": typo_qc,
                "saved_slides": saved_slides,
                "reopened_slides": reopened_slides,
            }))


if __name__ == "__main__":
    data = json.loads(sys.stdin.read())
    asyncio.run(run_deck_build(data))
