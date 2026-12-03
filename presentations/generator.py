import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document as DocxDocument
from docx.shared import Inches, Pt, RGBColor as DocxRGB
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches as PptInches, Pt as PptPt

from core.config import settings
from core.database import db


# Executive Dark-Slate & Emerald Palette
NAVY = RGBColor(15, 23, 42)
SLATE = RGBColor(30, 41, 59)
EMERALD = RGBColor(16, 185, 129)
GOLD = RGBColor(245, 158, 11)
WHITE = RGBColor(248, 250, 252)
MUTED = RGBColor(148, 163, 184)


def _find_soffice() -> Optional[str]:
    for candidate in (
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ):
        if candidate and Path(candidate).exists():
            return candidate
    return None


def _set_slide_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _generate_chart_image(chart_data: Dict[str, Any], out_img: Path) -> Path:
    labels = chart_data.get("labels", ["Q1", "Q2", "Q3", "Q4"])
    values = chart_data.get("values", [100, 180, 290, 450])
    title = chart_data.get("title", "Projected Growth")

    fig, ax = plt.subplots(figsize=(6.5, 3.6), dpi=160)
    fig.patch.set_facecolor("#0F172A")
    ax.set_facecolor("#1E293B")
    bars = ax.bar(labels, values, color="#10B981", width=0.55)
    ax.set_title(title, color="#F8FAFC", fontsize=12, fontweight="bold", pad=10)
    ax.tick_params(colors="#CBD5E1", labelsize=9)
    for spine in ax.spines.values():
        spine.set_color("#334155")
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h, f"{h:,.0f}", ha="center", va="bottom", color="#F8FAFC", fontsize=8)
    plt.tight_layout()
    plt.savefig(out_img, facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_img


def check_pptx_overflow(prs: Presentation) -> List[Dict[str, Any]]:
    """Heuristic overflow detector for PPTX text frames."""
    warnings: List[Dict[str, Any]] = []
    for s_idx, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            tf = shape.text_frame
            total_chars = sum(len(p.text) for p in tf.paragraphs)
            num_paras = len(tf.paragraphs)
            height_inches = shape.height / 914400.0
            width_inches = shape.width / 914400.0
            if height_inches <= 0 or width_inches <= 0:
                continue
            chars_per_line = max(20, int(width_inches * 11))
            est_lines = sum(max(1, (len(p.text) // chars_per_line) + 1) for p in tf.paragraphs)
            max_lines = max(1, int(height_inches * 3.2))
            if est_lines > max_lines and total_chars > 80:
                warnings.append(
                    {
                        "slide": s_idx,
                        "estimated_lines": est_lines,
                        "capacity_lines": max_lines,
                        "preview": tf.text[:60],
                    }
                )
    return warnings


def create_pptx(
    title: str,
    subtitle: str,
    slides_spec: List[Dict[str, Any]],
    deck_type: str = "pitch_deck",
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a polished, editable PPTX deck with overflow detection and optional charts/tables."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    safe = (filename or f"{deck_type}_{uuid.uuid4().hex[:6]}").rstrip(".pptx")
    out_path = settings.OUTPUTS_DIR / f"{safe}.pptx"

    prs = Presentation()
    prs.slide_width = PptInches(13.333)
    prs.slide_height = PptInches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Slide 1: Cover
    cover = prs.slides.add_slide(blank_layout)
    _set_slide_bg(cover, NAVY)

    accent = cover.shapes.add_shape(1, PptInches(0.8), PptInches(1.8), PptInches(0.12), PptInches(3.2))
    accent.fill.solid()
    accent.fill.fore_color.rgb = EMERALD
    accent.line.fill.background()

    tb = cover.shapes.add_textbox(PptInches(1.2), PptInches(1.8), PptInches(11.0), PptInches(2.0))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = PptPt(40)
    p.font.bold = True
    p.font.color.rgb = WHITE

    sub_tb = cover.shapes.add_textbox(PptInches(1.2), PptInches(3.8), PptInches(10.5), PptInches(1.4))
    sub_tf = sub_tb.text_frame
    sub_tf.word_wrap = True
    sp = sub_tf.paragraphs[0]
    sp.text = subtitle
    sp.font.size = PptPt(20)
    sp.font.color.rgb = MUTED

    footer_tb = cover.shapes.add_textbox(PptInches(1.2), PptInches(6.5), PptInches(10.5), PptInches(0.5))
    fp = footer_tb.text_frame.paragraphs[0]
    fp.text = f"V Business Intelligence  |  {deck_type.replace('_', ' ').title()}"
    fp.font.size = PptPt(12)
    fp.font.color.rgb = GOLD

    # Content Slides
    for idx, spec in enumerate(slides_spec, start=2):
        slide = prs.slides.add_slide(blank_layout)
        _set_slide_bg(slide, NAVY)

        # Header bar
        hdr = slide.shapes.add_textbox(PptInches(0.7), PptInches(0.45), PptInches(11.8), PptInches(0.8))
        hp = hdr.text_frame.paragraphs[0]
        hp.text = spec.get("title", f"Slide {idx}")
        hp.font.size = PptPt(26)
        hp.font.bold = True
        hp.font.color.rgb = WHITE

        line = slide.shapes.add_shape(1, PptInches(0.7), PptInches(1.2), PptInches(11.9), PptInches(0.03))
        line.fill.solid()
        line.fill.fore_color.rgb = EMERALD
        line.line.fill.background()

        bullets = spec.get("bullets", [])
        table_data = spec.get("table")
        chart_data = spec.get("chart")

        if table_data and len(table_data) > 0:
            rows_n = len(table_data)
            cols_n = len(table_data[0])
            tbl_shape = slide.shapes.add_table(rows_n, cols_n, PptInches(0.7), PptInches(1.55), PptInches(11.9), PptInches(4.8))
            tbl = tbl_shape.table
            for r_i, row in enumerate(table_data):
                for c_i, val in enumerate(row):
                    cell = tbl.cell(r_i, c_i)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = SLATE if r_i > 0 else EMERALD
                    cp = cell.text_frame.paragraphs[0]
                    cp.text = str(val)
                    cp.font.size = PptPt(13)
                    cp.font.bold = (r_i == 0)
                    cp.font.color.rgb = NAVY if r_i == 0 else WHITE
        elif chart_data:
            # Split layout: bullets left, chart right
            body_tb = slide.shapes.add_textbox(PptInches(0.7), PptInches(1.55), PptInches(5.6), PptInches(5.2))
            btf = body_tb.text_frame
            btf.word_wrap = True
            for b_i, b_text in enumerate(bullets[:6]):
                bp = btf.paragraphs[0] if b_i == 0 else btf.add_paragraph()
                bp.text = f"•  {b_text}"
                bp.font.size = PptPt(16)
                bp.font.color.rgb = WHITE
                bp.space_after = PptPt(12)

            chart_img = settings.OUTPUTS_DIR / f"_tmp_chart_{uuid.uuid4().hex[:6]}.png"
            _generate_chart_image(chart_data, chart_img)
            slide.shapes.add_picture(str(chart_img), PptInches(6.5), PptInches(1.65), width=PptInches(6.1))
            chart_img.unlink(missing_ok=True)
        else:
            body_tb = slide.shapes.add_textbox(PptInches(0.75), PptInches(1.55), PptInches(11.7), PptInches(5.2))
            btf = body_tb.text_frame
            btf.word_wrap = True
            for b_i, b_text in enumerate(bullets[:8]):
                bp = btf.paragraphs[0] if b_i == 0 else btf.add_paragraph()
                bp.text = f"•  {b_text}"
                bp.font.size = PptPt(18)
                bp.font.color.rgb = WHITE
                bp.space_after = PptPt(14)

        # Slide number
        num_tb = slide.shapes.add_textbox(PptInches(12.1), PptInches(6.95), PptInches(0.8), PptInches(0.4))
        np = num_tb.text_frame.paragraphs[0]
        np.text = str(idx)
        np.alignment = PP_ALIGN.RIGHT
        np.font.size = PptPt(11)
        np.font.color.rgb = MUTED

    overflow_warnings = check_pptx_overflow(prs)
    prs.save(str(out_path))

    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    validated = out_path.exists() and size_bytes > 0 and len(prs.slides) == len(slides_spec) + 1

    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=title,
        file_type="pptx",
        module="presentations",
        filepath=str(out_path),
        size_bytes=size_bytes,
        validated=validated,
    )
    return {
        "filepath": str(out_path),
        "slide_count": len(prs.slides),
        "size_bytes": size_bytes,
        "overflow_warnings": overflow_warnings,
        "validated": validated,
    }


def create_docx(
    title: str,
    sections: List[Dict[str, Any]],
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a structured, editable DOCX business document."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    safe = (filename or f"document_{uuid.uuid4().hex[:6]}").rstrip(".docx")
    out_path = settings.OUTPUTS_DIR / f"{safe}.docx"

    doc = DocxDocument()
    heading = doc.add_heading(title, level=0)
    for run in heading.runs:
        run.font.color.rgb = DocxRGB(15, 23, 42)

    for sec in sections:
        doc.add_heading(sec.get("heading", "Section"), level=1)
        body = sec.get("body", "")
        if body:
            p = doc.add_paragraph(body)
            p.paragraph_format.space_after = Pt(6)
        for bullet in sec.get("bullets", []):
            doc.add_paragraph(str(bullet), style="List Bullet")
        table_data = sec.get("table")
        if table_data and len(table_data) > 0:
            tbl = doc.add_table(rows=len(table_data), cols=len(table_data[0]))
            tbl.style = "Table Grid"
            for r_i, row in enumerate(table_data):
                for c_i, val in enumerate(row):
                    tbl.cell(r_i, c_i).text = str(val)

    doc.save(str(out_path))
    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    validated = out_path.exists() and size_bytes > 0

    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=title,
        file_type="docx",
        module="presentations",
        filepath=str(out_path),
        size_bytes=size_bytes,
        validated=validated,
    )
    return {"filepath": str(out_path), "size_bytes": size_bytes, "validated": validated}


def _rgb_tuple(rgb_obj, default=(0.06, 0.09, 0.16)):
    try:
        if rgb_obj is not None:
            return (rgb_obj[0] / 255.0, rgb_obj[1] / 255.0, rgb_obj[2] / 255.0)
    except Exception:
        pass
    return default


def _winansi_safe(text: str) -> str:
    return (
        text.replace("•", "-")
        .replace("—", "--")
        .replace("–", "-")
        .replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("₹", "INR ")
    )


def _fallback_pdf_from_pptx_or_docx(input_path: Path, pdf_path: Path) -> None:
    """Coordinate-accurate offline PDF renderer for PPTX/DOCX using PyMuPDF + Matplotlib."""
    import fitz
    from pptx.enum.shapes import MSO_SHAPE

    doc = fitz.open()
    ext = input_path.suffix.lower()
    if ext == ".pptx":
        prs = Presentation(str(input_path))
        scale = 72.0 / 914400.0  # EMU -> PDF points (13.333 in = 960 pt, 7.5 in = 540 pt)
        pw = prs.slide_width * scale
        ph = prs.slide_height * scale

        for idx, slide in enumerate(prs.slides, start=1):
            page = doc.new_page(width=pw, height=ph)
            bg_rgb = (0.06, 0.09, 0.16)
            try:
                if slide.background.fill.type is not None:
                    bg_rgb = _rgb_tuple(slide.background.fill.fore_color.rgb, bg_rgb)
            except Exception:
                pass
            page.draw_rect(fitz.Rect(0, 0, pw, ph), color=bg_rgb, fill=bg_rgb)

            for shape in slide.shapes:
                x1 = shape.left * scale
                y1 = shape.top * scale
                x2 = (shape.left + shape.width) * scale
                y2 = (shape.top + shape.height) * scale
                rect = fitz.Rect(x1, y1, max(x1 + 2, x2), max(y1 + 2, y2))

                if shape.has_chart:
                    try:
                        ch = shape.chart
                        cats = [str(c) for c in ch.plots[0].categories]
                        vals = [float(v or 0) for v in ch.plots[0].series[0].values]
                        c_title = ch.chart_title.text_frame.text if ch.has_title else "Chart"
                        bg_hex = "#{:02x}{:02x}{:02x}".format(*(int(c * 255) for c in bg_rgb))
                        tmp_img = pdf_path.with_name(f"_tmp_pdf_ch_{uuid.uuid4().hex[:6]}.png")
                        fig, ax = plt.subplots(figsize=(max(3.0, (x2 - x1) / 72.0), max(2.0, (y2 - y1) / 72.0)), dpi=150)
                        fig.patch.set_facecolor(bg_hex)
                        ax.set_facecolor(bg_hex)
                        bars = ax.bar(cats, vals, color="#10B981", width=0.52)
                        txt_col = "#F8FAFC" if sum(bg_rgb) < 1.5 else "#0F172A"
                        ax.set_title(_winansi_safe(c_title), color=txt_col, fontsize=11, fontweight="bold", pad=8)
                        ax.tick_params(colors=txt_col, labelsize=8)
                        for sp in ax.spines.values():
                            sp.set_color("#475569")
                        for b in bars:
                            h = b.get_height()
                            ax.text(b.get_x() + b.get_width() / 2, h, f"{h:,.0f}", ha="center", va="bottom", color=txt_col, fontsize=8)
                        plt.tight_layout()
                        plt.savefig(tmp_img, facecolor=fig.get_facecolor())
                        plt.close(fig)
                        page.insert_image(rect, filename=str(tmp_img))
                        tmp_img.unlink(missing_ok=True)
                    except Exception:
                        pass
                    continue

                if shape.has_table:
                    tbl = shape.table
                    rows_n = len(tbl.rows)
                    cols_n = len(tbl.columns)
                    if rows_n > 0 and cols_n > 0:
                        row_h = (y2 - y1) / rows_n
                        col_w = (x2 - x1) / cols_n
                        for r_i, row in enumerate(tbl.rows):
                            for c_i, cell in enumerate(row.cells):
                                cr = fitz.Rect(x1 + c_i * col_w, y1 + r_i * row_h, x1 + (c_i + 1) * col_w, y1 + (r_i + 1) * row_h)
                                fill_c = (0.12, 0.16, 0.23)
                                try:
                                    fill_c = _rgb_tuple(cell.fill.fore_color.rgb, fill_c)
                                except Exception:
                                    pass
                                page.draw_rect(cr, color=(0.25, 0.32, 0.42), fill=fill_c, width=0.6)
                                txt_c = (0.97, 0.98, 0.99) if sum(fill_c) < 1.5 else (0.06, 0.09, 0.16)
                                page.insert_textbox(fitz.Rect(cr.x0 + 4, cr.y0 + 4, cr.x1 - 4, cr.y1 - 2), _winansi_safe(cell.text), fontsize=10, color=txt_c, fontname="helv")
                    continue

                # Draw shape background / border if present
                fill_c = None
                border_c = None
                try:
                    if shape.fill.type is not None:
                        fill_c = _rgb_tuple(shape.fill.fore_color.rgb, None)
                except Exception:
                    pass
                try:
                    if shape.line.fill.type is not None:
                        border_c = _rgb_tuple(shape.line.color.rgb, None)
                except Exception:
                    pass

                if fill_c is not None or border_c is not None:
                    try:
                        if getattr(shape, "auto_shape_type", None) == MSO_SHAPE.OVAL:
                            page.draw_oval(rect, color=border_c or fill_c, fill=fill_c, width=1.0)
                        else:
                            page.draw_rect(rect, color=border_c or fill_c, fill=fill_c, width=1.0)
                    except Exception:
                        page.draw_rect(rect, color=border_c or fill_c, fill=fill_c, width=1.0)

                if shape.has_text_frame:
                    tf = shape.text_frame
                    cur_y = y1 + 6
                    for p in tf.paragraphs:
                        txt = _winansi_safe(p.text.strip())
                        if not txt:
                            continue
                        fsize = float(p.font.size.pt) if p.font.size else 13.0
                        fcolor = (0.97, 0.98, 0.99) if sum(bg_rgb) < 1.5 else (0.06, 0.09, 0.16)
                        try:
                            if p.font.color and p.font.color.rgb:
                                fcolor = _rgb_tuple(p.font.color.rgb, fcolor)
                        except Exception:
                            pass
                        box_h = max(fsize * 1.4, y2 - cur_y)
                        trect = fitz.Rect(x1 + 8, cur_y, max(x1 + 20, x2 - 8), min(y2, cur_y + box_h))
                        page.insert_textbox(trect, txt, fontsize=fsize, color=fcolor, fontname="helv")
                        lines_est = max(1, (len(txt) // max(18, int((x2 - x1) / (fsize * 0.52)))) + 1)
                        cur_y += lines_est * (fsize * 1.28) + 4
    elif ext == ".docx":
        d = DocxDocument(str(input_path))
        page = doc.new_page(width=595, height=842)
        y = 50
        for para in d.paragraphs:
            txt = _winansi_safe(para.text.strip())
            if not txt:
                continue
            if y > 780:
                page = doc.new_page(width=595, height=842)
                y = 50
            h = max(22, (len(txt) // 75 + 1) * 16)
            page.insert_textbox(fitz.Rect(48, y, 547, y + h + 10), txt, fontsize=11, color=(0.1, 0.1, 0.12), fontname="helv")
            y += h + 6
    doc.save(str(pdf_path))
    doc.close()


def export_to_pdf(input_path: Path) -> Dict[str, Any]:
    """Convert PPTX or DOCX to PDF via LibreOffice headless, with pure-Python PyMuPDF fallback."""
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    pdf_path = input_path.with_suffix(".pdf")
    soffice = _find_soffice()
    method = "libreoffice"
    if soffice:
        out_dir = input_path.parent
        cmd = [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(input_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if proc.returncode != 0 or not pdf_path.exists():
            method = "pymupdf_fallback"
            _fallback_pdf_from_pptx_or_docx(input_path, pdf_path)
    else:
        method = "pymupdf_fallback"
        _fallback_pdf_from_pptx_or_docx(input_path, pdf_path)

    if not pdf_path.exists():
        raise RuntimeError("PDF output file was not created.")

    header = pdf_path.read_bytes()[:5]
    validated = header == b"%PDF-" and pdf_path.stat().st_size > 0
    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=pdf_path.stem,
        file_type="pdf",
        module="presentations",
        filepath=str(pdf_path),
        size_bytes=pdf_path.stat().st_size,
        validated=validated,
    )
    return {"filepath": str(pdf_path), "size_bytes": pdf_path.stat().st_size, "validated": validated, "method": method}
