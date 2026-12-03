"""Native Editable PowerPoint Slide Design Engine, Versioning, and Multi-Format Exporter."""
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from core.config import settings
from core.database import db
from finance.engine import FinancialInputs, compute_financial_model, export_financial_workbook
from presentations.generator import create_docx, export_to_pdf
from presentations.ingestion import get_required_attributions
from presentations.matcher import assign_slide_layouts
from presentations.quality_checker import audit_presentation
from presentations.template_universe import THEME_BY_ID, THEMES, ThemeSpec


VERSIONS_DIR = settings.BASE_DIR / "presentations" / "versions"
PREVIEWS_DIR = settings.OUTPUTS_DIR / "previews"


def _rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_card(slide, left: float, top: float, width: float, height: float, fill_hex: str, border_hex: Optional[str] = None):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(fill_hex)
    if border_hex:
        shape.line.color.rgb = _rgb(border_hex)
        shape.line.width = Pt(1.2)
    else:
        shape.line.fill.background()
    return shape


def _add_native_chart(slide, chart_spec: Dict[str, Any], theme: ThemeSpec, left: float, top: float, width: float, height: float) -> None:
    labels = [str(x) for x in chart_spec.get("labels", ["Q1", "Q2", "Q3", "Q4"])]
    values = [float(x) for x in chart_spec.get("values", [10, 25, 45, 70])]
    series_name = str(chart_spec.get("unit") or chart_spec.get("series_name") or "Value")

    chart_data = CategoryChartData()
    chart_data.categories = labels
    chart_data.add_series(series_name, values)

    ctype_key = str(chart_spec.get("chart_type", "column_clustered")).lower()
    chart_map = {
        "column_clustered": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "column_stacked": XL_CHART_TYPE.COLUMN_STACKED,
        "bar_clustered": XL_CHART_TYPE.BAR_CLUSTERED,
        "line_markers": XL_CHART_TYPE.LINE_MARKERS,
        "area_stacked": XL_CHART_TYPE.AREA_STACKED,
        "pie_clean": XL_CHART_TYPE.PIE,
        "doughnut_kpi": XL_CHART_TYPE.DOUGHNUT,
    }
    xl_type = chart_map.get(ctype_key, XL_CHART_TYPE.COLUMN_CLUSTERED)
    chart_frame = slide.shapes.add_chart(xl_type, Inches(left), Inches(top), Inches(width), Inches(height), chart_data)
    chart = chart_frame.chart
    chart.has_title = True
    chart.chart_title.text_frame.text = str(chart_spec.get("title", "Projected Performance"))
    chart.chart_title.text_frame.paragraphs[0].font.size = Pt(13)
    chart.chart_title.text_frame.paragraphs[0].font.color.rgb = _rgb(theme.text_hex)
    chart.has_legend = ctype_key in ("pie_clean", "doughnut_kpi")
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM

    # Apply theme primary color to series
    try:
        plot = chart.plots[0]
        if plot.series:
            plot.series[0].format.fill.solid()
            plot.series[0].format.fill.fore_color.rgb = _rgb(theme.primary_hex)
    except Exception:
        pass


def _render_cover(slide, title: str, subtitle: str, theme: ThemeSpec, logo_path: Optional[str] = None) -> None:
    _set_bg(slide, _rgb(theme.bg_hex))
    style = theme.cover_style

    if style == "top_banner":
        banner = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(1.4))
        banner.fill.solid()
        banner.fill.fore_color.rgb = _rgb(theme.primary_hex)
        banner.line.fill.background()
    elif style == "split_hero":
        panel = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(8.6), Inches(0), Inches(4.733), Inches(7.5))
        panel.fill.solid()
        panel.fill.fore_color.rgb = _rgb(theme.surface_hex)
        panel.line.fill.background()
        accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(8.55), Inches(0), Inches(0.08), Inches(7.5))
        accent.fill.solid()
        accent.fill.fore_color.rgb = _rgb(theme.accent_hex)
        accent.line.fill.background()
    elif style == "diagonal_band":
        band = slide.shapes.add_shape(MSO_SHAPE.PARALLELOGRAM, Inches(9.2), Inches(-0.5), Inches(4.8), Inches(8.5))
        band.fill.solid()
        band.fill.fore_color.rgb = _rgb(theme.primary_hex)
        band.line.fill.background()
    elif style == "left_bar":
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.75), Inches(1.75), Inches(0.14), Inches(3.6))
        bar.fill.solid()
        bar.fill.fore_color.rgb = _rgb(theme.primary_hex)
        bar.line.fill.background()

    title_left = 1.2 if style != "centered_minimal" else 1.5
    title_width = 7.0 if style in ("split_hero", "diagonal_band") else 10.5

    # Executive category badge above cover title
    badge_w = min(5.4, max(2.8, len(theme.category) * 0.13))
    badge_left = title_left if style != "centered_minimal" else (13.333 - badge_w) / 2
    badge = _add_card(slide, badge_left, 1.35, badge_w, 0.42, theme.surface_hex, theme.accent_hex)
    bp = badge.text_frame.paragraphs[0]
    bp.text = theme.category.upper()
    bp.font.name = theme.body_font
    bp.font.size = Pt(10)
    bp.font.bold = True
    bp.font.color.rgb = _rgb(theme.accent_hex)
    bp.alignment = PP_ALIGN.CENTER

    tb = slide.shapes.add_textbox(Inches(title_left), Inches(2.0), Inches(title_width), Inches(2.1))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = theme.title_font
    p.font.size = Pt(38)
    p.font.bold = True
    p.font.color.rgb = _rgb(theme.text_hex)
    if style == "centered_minimal":
        p.alignment = PP_ALIGN.CENTER

    stb = slide.shapes.add_textbox(Inches(title_left), Inches(4.2), Inches(title_width), Inches(1.2))
    stf = stb.text_frame
    stf.word_wrap = True
    sp = stf.paragraphs[0]
    sp.text = subtitle
    sp.font.name = theme.body_font
    sp.font.size = Pt(19)
    sp.font.color.rgb = _rgb(theme.muted_hex)
    if style == "centered_minimal":
        sp.alignment = PP_ALIGN.CENTER

    if logo_path and Path(logo_path).exists():
        try:
            slide.shapes.add_picture(logo_path, Inches(11.4), Inches(0.4), height=Inches(0.7))
        except Exception:
            pass

    ftb = slide.shapes.add_textbox(Inches(title_left), Inches(6.6), Inches(10.0), Inches(0.45))
    fp = ftb.text_frame.paragraphs[0]
    fp.text = f"V Business Intelligence  |  Theme: {theme.name}"
    fp.font.name = theme.body_font
    fp.font.size = Pt(11)
    fp.font.color.rgb = _rgb(theme.accent_hex)
    if style == "centered_minimal":
        fp.alignment = PP_ALIGN.CENTER


def _render_header(slide, title: str, theme: ThemeSpec, slide_num: int, attribution: str = "") -> None:
    _set_bg(slide, _rgb(theme.bg_hex))
    if theme.header_style == "pill":
        pill = _add_card(slide, 0.65, 0.38, 12.0, 0.72, theme.surface_hex, theme.primary_hex)
        pill.text_frame.text = ""
    elif theme.header_style == "sidebar_tag":
        tag = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(0.42), Inches(0.12), Inches(0.62))
        tag.fill.solid()
        tag.fill.fore_color.rgb = _rgb(theme.accent_hex)
        tag.line.fill.background()

    hdr = slide.shapes.add_textbox(Inches(0.85), Inches(0.42), Inches(11.5), Inches(0.65))
    hp = hdr.text_frame.paragraphs[0]
    hp.text = title
    hp.font.name = theme.title_font
    hp.font.size = Pt(24)
    hp.font.bold = True
    hp.font.color.rgb = _rgb(theme.text_hex)

    if theme.header_style in ("underline", "minimal"):
        line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.18), Inches(12.0), Inches(0.03))
        line.fill.solid()
        line.fill.fore_color.rgb = _rgb(theme.primary_hex)
        line.line.fill.background()

    # Footer + page number + attribution
    if attribution:
        atb = slide.shapes.add_textbox(Inches(0.65), Inches(6.98), Inches(10.5), Inches(0.35))
        ap = atb.text_frame.paragraphs[0]
        ap.text = attribution[:110]
        ap.font.name = theme.body_font
        ap.font.size = Pt(9)
        ap.font.color.rgb = _rgb(theme.muted_hex)

    ntb = slide.shapes.add_textbox(Inches(12.0), Inches(6.95), Inches(0.75), Inches(0.35))
    np = ntb.text_frame.paragraphs[0]
    np.text = str(slide_num)
    np.alignment = PP_ALIGN.RIGHT
    np.font.name = theme.body_font
    np.font.size = Pt(11)
    np.font.color.rgb = _rgb(theme.muted_hex)


def _render_bullets_box(slide, bullets: List[str], theme: ThemeSpec, left: float, top: float, width: float, height: float, font_size: int = 16) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, b in enumerate(bullets[:7]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = f"•  {b}"
        p.font.name = theme.body_font
        p.font.size = Pt(font_size)
        p.font.color.rgb = _rgb(theme.text_hex)
        p.space_after = Pt(10)


def _render_content_slide(slide, spec: Dict[str, Any], theme: ThemeSpec, slide_num: int, attribution: str = "") -> None:
    if spec.get("role") == "section_divider":
        _set_bg(slide, _rgb(theme.primary_hex))
        tb = slide.shapes.add_textbox(Inches(1.2), Inches(2.6), Inches(10.9), Inches(2.0))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = spec.get("title", f"Section {slide_num}")
        p.font.name = theme.title_font
        p.font.size = Pt(36)
        p.font.bold = True
        p.font.color.rgb = _rgb(theme.bg_hex if theme.is_dark else "#FFFFFF")
        if spec.get("notes"):
            slide.notes_slide.notes_text_frame.text = str(spec["notes"])
        return

    _render_header(slide, spec.get("title", f"Slide {slide_num}"), theme, slide_num, attribution=attribution)
    layout_id = spec.get("layout_id", "executive_summary__classic")
    family = layout_id.split("__")[0]
    variant = layout_id.split("__")[1] if "__" in layout_id else "classic"
    bullets = [str(x) for x in spec.get("bullets", [])]
    table_data = spec.get("table")
    chart_data = spec.get("chart")
    kpis = spec.get("kpis", [])

    # Speaker notes
    if spec.get("notes"):
        slide.notes_slide.notes_text_frame.text = str(spec["notes"])

    # Optional KPI Callout Strip at top
    top_y = 1.45
    if kpis:
        k_count = min(len(kpis), 4)
        kw = (11.9 - 0.2 * (k_count - 1)) / k_count
        for ki, kpi in enumerate(kpis[:k_count]):
            kx = 0.7 + ki * (kw + 0.2)
            kc = _add_card(slide, kx, 1.4, kw, 1.05, theme.surface_hex, theme.accent_hex)
            ktf = kc.text_frame
            ktf.word_wrap = True
            kp1 = ktf.paragraphs[0]
            kp1.text = str(kpi.get("value", "--"))
            kp1.font.name = theme.title_font
            kp1.font.size = Pt(20)
            kp1.font.bold = True
            kp1.font.color.rgb = _rgb(theme.primary_hex)
            kp2 = ktf.add_paragraph()
            kp2.text = str(kpi.get("label", ""))
            kp2.font.name = theme.body_font
            kp2.font.size = Pt(11)
            kp2.font.color.rgb = _rgb(theme.muted_hex)
        top_y = 2.65

    # 1. Native Editable Table
    if table_data and len(table_data) > 0:
        rows_n, cols_n = len(table_data), len(table_data[0])
        tbl = slide.shapes.add_table(rows_n, cols_n, Inches(0.7), Inches(1.45), Inches(11.9), Inches(5.0)).table
        for r_i, row in enumerate(table_data):
            for c_i, val in enumerate(row):
                cell = tbl.cell(r_i, c_i)
                cell.fill.solid()
                cell.fill.fore_color.rgb = _rgb(theme.primary_hex if r_i == 0 else theme.surface_hex)
                cp = cell.text_frame.paragraphs[0]
                cp.text = str(val)
                cp.font.name = theme.body_font
                cp.font.size = Pt(12)
                cp.font.bold = (r_i == 0)
                cp.font.color.rgb = _rgb(theme.bg_hex if r_i == 0 and theme.is_dark else theme.text_hex)
        return

    # 2. Native Editable Chart + Insight Bullets
    if chart_data:
        if variant == "chart_left":
            _add_native_chart(slide, chart_data, theme, 0.7, 1.45, 6.2, 5.1)
            _add_card(slide, 7.1, 1.45, 5.5, 5.1, theme.surface_hex, theme.primary_hex)
            _render_bullets_box(slide, bullets, theme, 7.35, 1.7, 5.0, 4.6, font_size=15)
        else:
            _add_card(slide, 0.7, 1.45, 5.5, 5.1, theme.surface_hex, theme.primary_hex)
            _render_bullets_box(slide, bullets, theme, 0.95, 1.7, 5.0, 4.6, font_size=15)
            _add_native_chart(slide, chart_data, theme, 6.45, 1.45, 6.2, 5.1)
        return

    # 3. Specialized Native Business Frameworks & Infographics
    if family == "market_sizing":
        # Concentric TAM/SAM/SOM native circles + cards on right
        for idx, (lbl, sz, col) in enumerate([("TAM", 4.2, theme.surface_hex), ("SAM", 3.0, theme.primary_hex), ("SOM", 1.8, theme.accent_hex)]):
            offset = (4.2 - sz) / 2
            c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.9 + offset), Inches(1.6 + offset), Inches(sz), Inches(sz))
            c.fill.solid()
            c.fill.fore_color.rgb = _rgb(col)
            c.line.color.rgb = _rgb(theme.text_hex)
            p = c.text_frame.paragraphs[0]
            p.text = lbl
            p.font.bold = True
            p.font.size = Pt(13)
            p.font.color.rgb = _rgb(theme.bg_hex if col != theme.surface_hex else theme.text_hex)
        _add_card(slide, 5.6, 1.55, 7.0, 4.9, theme.surface_hex, theme.primary_hex)
        _render_bullets_box(slide, bullets, theme, 5.85, 1.8, 6.5, 4.4, font_size=15)
        return

    if family in ("process_diagram", "roadmap_timeline", "gantt_schedule"):
        # Horizontal chevron process / milestone track
        items = bullets[:5] or ["Phase 1: Discovery", "Phase 2: Pilot", "Phase 3: Scale"]
        n = len(items)
        w = (11.8 - 0.2 * (n - 1)) / n
        for i, txt in enumerate(items):
            x = 0.7 + i * (w + 0.2)
            shp_type = MSO_SHAPE.CHEVRON if family == "process_diagram" else MSO_SHAPE.ROUNDED_RECTANGLE
            card = slide.shapes.add_shape(shp_type, Inches(x), Inches(2.1), Inches(w), Inches(2.9))
            card.fill.solid()
            card.fill.fore_color.rgb = _rgb(theme.surface_hex)
            card.line.color.rgb = _rgb(theme.primary_hex if i % 2 == 0 else theme.accent_hex)
            tf = card.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = f"Step {i+1}\n\n{txt}"
            p.font.name = theme.body_font
            p.font.size = Pt(13)
            p.font.color.rgb = _rgb(theme.text_hex)
        return

    if family in ("swot_pestle", "risk_matrix", "bmc_canvas"):
        # 2x2 Quadrant Grid
        items = bullets[:4] + [""] * max(0, 4 - len(bullets))
        coords = [(0.7, 1.45), (6.75, 1.45), (0.7, 4.15), (6.75, 4.15)]
        for i, (x, y) in enumerate(coords):
            card = _add_card(slide, x, y, 5.85, 2.45, theme.surface_hex, theme.primary_hex if i < 2 else theme.accent_hex)
            tf = card.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = items[i] or f"Quadrant {i+1}"
            p.font.name = theme.body_font
            p.font.size = Pt(14)
            p.font.color.rgb = _rgb(theme.text_hex)
        return

    if family == "before_after" or variant in ("split_left", "split_right"):
        _add_card(slide, 0.7, 1.5, 5.75, 5.0, theme.surface_hex, theme.primary_hex)
        _add_card(slide, 6.85, 1.5, 5.75, 5.0, theme.surface_hex, theme.accent_hex)
        mid = max(1, len(bullets) // 2)
        _render_bullets_box(slide, bullets[:mid], theme, 0.95, 1.75, 5.25, 4.5, font_size=15)
        _render_bullets_box(slide, bullets[mid:] or ["Key outcome & impact"], theme, 7.1, 1.75, 5.25, 4.5, font_size=15)
        return

    if variant in ("three_column", "four_card", "kpi_header"):
        cols = min(max(len(bullets), 2), 4 if variant == "four_card" else 3)
        card_w = (11.9 - 0.25 * (cols - 1)) / cols
        for i in range(cols):
            x = 0.7 + i * (card_w + 0.25)
            card = _add_card(slide, x, 1.65, card_w, 4.6, theme.surface_hex, theme.primary_hex if i % 2 == 0 else theme.accent_hex)
            tf = card.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = bullets[i] if i < len(bullets) else ""
            p.font.name = theme.body_font
            p.font.size = Pt(15)
            p.font.color.rgb = _rgb(theme.text_hex)
        return

    # Default clean card + bullets
    card_h = max(2.2, 6.6 - top_y)
    _add_card(slide, 0.7, top_y, 11.9, card_h, theme.surface_hex, theme.primary_hex)
    _render_bullets_box(slide, bullets, theme, 1.0, top_y + 0.25, 11.3, card_h - 0.5, font_size=17)


def render_themed_pptx(
    deck_spec: Dict[str, Any],
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Render a full themed, layout-diverse, editable PPTX from a deck specification."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    theme_id = deck_spec.get("theme_id", "obsidian_emerald")
    base_theme = THEME_BY_ID.get(theme_id, THEMES[0])

    # Apply optional user typography/color overrides without mutating global theme
    overrides = deck_spec.get("theme_overrides") or {}
    theme = ThemeSpec(
        id=base_theme.id,
        name=base_theme.name,
        category=base_theme.category,
        visual_system=base_theme.visual_system,
        bg_hex=overrides.get("bg_hex", base_theme.bg_hex),
        surface_hex=overrides.get("surface_hex", base_theme.surface_hex),
        primary_hex=overrides.get("primary_hex", base_theme.primary_hex),
        accent_hex=overrides.get("accent_hex", base_theme.accent_hex),
        text_hex=overrides.get("text_hex", base_theme.text_hex),
        muted_hex=overrides.get("muted_hex", base_theme.muted_hex),
        title_font=overrides.get("title_font", base_theme.title_font),
        body_font=overrides.get("body_font", base_theme.body_font),
        cover_style=base_theme.cover_style,
        header_style=base_theme.header_style,
        is_dark=base_theme.is_dark,
        formality=base_theme.formality,
        chart_palette=base_theme.chart_palette,
    )

    slides = assign_slide_layouts(deck_spec.get("slides", []), content_density=deck_spec.get("density", "medium"))
    attributions = get_required_attributions()
    attr_footer = " | ".join(attributions) if attributions else ""

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    cover = prs.slides.add_slide(blank)
    _render_cover(
        cover,
        title=deck_spec.get("title", "Presentation"),
        subtitle=deck_spec.get("subtitle", "V Business Intelligence"),
        theme=theme,
        logo_path=deck_spec.get("logo_path"),
    )

    for idx, s in enumerate(slides, start=2):
        sl = prs.slides.add_slide(blank)
        _render_content_slide(sl, s, theme, idx, attribution=attr_footer if idx == len(slides) + 1 else "")

    safe = (filename or f"deck_{uuid.uuid4().hex[:6]}").rstrip(".pptx")
    out_path = settings.OUTPUTS_DIR / f"{safe}.pptx"
    prs.save(str(out_path))

    quality = audit_presentation(str(out_path), deck_spec={"theme_id": theme.id, "slides": slides})
    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=deck_spec.get("title", safe),
        file_type="pptx",
        module="presentation_universe",
        filepath=str(out_path),
        size_bytes=size_bytes,
        validated=size_bytes > 0,
    )
    return {
        "filepath": str(out_path),
        "theme_id": theme.id,
        "theme_name": theme.name,
        "slide_count": len(prs.slides),
        "size_bytes": size_bytes,
        "quality": quality,
        "layouts_used": [s.get("layout_id") for s in slides],
    }


def render_handout_pdf(pptx_path: Path, deck_spec: Dict[str, Any]) -> Path:
    """Create a 2-slides-per-page PDF handout with speaker notes."""
    pdf_res = export_to_pdf(pptx_path)
    slides_pdf = fitz.open(pdf_res["filepath"])
    handout = fitz.open()
    slides_meta = deck_spec.get("slides", [])

    for i in range(0, len(slides_pdf), 2):
        page = handout.new_page(width=595, height=842)
        for slot in range(2):
            idx = i + slot
            if idx >= len(slides_pdf):
                break
            y_top = 36 + slot * 395
            rect = fitz.Rect(36, y_top, 370, y_top + 190)
            page.show_pdf_page(rect, slides_pdf, idx)
            notes = ""
            if idx == 0:
                notes = f"Cover: {deck_spec.get('title', '')}"
            elif idx - 1 < len(slides_meta):
                s = slides_meta[idx - 1]
                notes = s.get("notes") or "\n".join(str(b) for b in s.get("bullets", [])[:4])
            page.insert_textbox(
                fitz.Rect(382, y_top, 560, y_top + 200),
                f"Slide {idx + 1} Notes:\n{notes[:450]}",
                fontsize=9,
                color=(0.15, 0.15, 0.2),
                fontname="helv",
            )

    handout_path = pptx_path.with_name(f"{pptx_path.stem}_handout.pdf")
    handout.save(str(handout_path))
    handout.close()
    slides_pdf.close()
    return handout_path


def render_slide_previews(pdf_path: Path, deck_id: str) -> List[str]:
    """Render each page of the exported PDF to a preview PNG."""
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    paths: List[str] = []
    for idx, page in enumerate(doc, start=1):
        pix = page.get_pixmap(dpi=110)
        out_img = PREVIEWS_DIR / f"{deck_id}_slide_{idx}.png"
        pix.save(str(out_img))
        paths.append(str(out_img))
    doc.close()
    return paths


def export_full_presentation_bundle(
    deck_spec: Dict[str, Any],
    filename: Optional[str] = None,
    finance_inputs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Export PPTX, PDF slides, PDF handouts, slide preview PNGs, DOCX report, and XLSX workbook."""
    deck_id = deck_spec.get("deck_id") or uuid.uuid4().hex[:8]
    pptx_res = render_themed_pptx(deck_spec, filename=filename or f"universe_{deck_id}")
    pptx_path = Path(pptx_res["filepath"])
    pdf_res = export_to_pdf(pptx_path)
    handout_path = render_handout_pdf(pptx_path, deck_spec)
    previews = render_slide_previews(Path(pdf_res["filepath"]), deck_id=deck_id)

    sections = [
        {"heading": s.get("title", "Slide"), "bullets": [str(b) for b in s.get("bullets", [])], "body": s.get("notes", "")}
        for s in deck_spec.get("slides", [])
    ]
    docx_res = create_docx(title=deck_spec.get("title", "Supporting Report"), sections=sections, filename=f"{pptx_path.stem}_report")

    fin_inp = FinancialInputs(**{k: v for k, v in (finance_inputs or {}).items() if k in FinancialInputs.__dataclass_fields__})
    fin_model = compute_financial_model(fin_inp)
    xlsx_path = export_financial_workbook(fin_model, filename=f"{pptx_path.stem}_financials")

    return {
        "deck_id": deck_id,
        "pptx": pptx_res,
        "pdf": pdf_res,
        "handout_pdf": str(handout_path),
        "previews": previews,
        "docx": docx_res,
        "xlsx": str(xlsx_path),
    }


# --- Deck Versioning ---
def save_deck_version(deck_id: str, deck_spec: Dict[str, Any], note: str = "Saved version") -> Dict[str, Any]:
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    vfile = VERSIONS_DIR / f"{deck_id}.json"
    history: List[Dict[str, Any]] = json.loads(vfile.read_text(encoding="utf-8")) if vfile.exists() else []
    version_num = len(history) + 1
    entry = {
        "version": version_num,
        "note": note,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "spec": deck_spec,
    }
    history.append(entry)
    vfile.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return {"deck_id": deck_id, "version": version_num, "total_versions": len(history)}


def list_deck_versions(deck_id: str) -> List[Dict[str, Any]]:
    vfile = VERSIONS_DIR / f"{deck_id}.json"
    if not vfile.exists():
        return []
    return json.loads(vfile.read_text(encoding="utf-8"))
