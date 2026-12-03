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


# Palettes: Executive Dark-Slate & Editorial Light (McKinsey/Sequoia style)
NAVY = RGBColor(15, 23, 42)
SLATE = RGBColor(30, 41, 59)
EMERALD = RGBColor(16, 185, 129)
GOLD = RGBColor(245, 158, 11)
WHITE = RGBColor(248, 250, 252)
MUTED = RGBColor(148, 163, 184)

ED_BG = RGBColor(250, 250, 250)       # #FAFAFA crisp off-white
ED_TEXT = RGBColor(17, 24, 39)       # #111827 deep charcoal
ED_ACCENT = RGBColor(4, 120, 87)     # #047857 muted emerald
ED_DIVIDER = RGBColor(229, 231, 235) # #E5E7EB 0.75pt hairline
ED_MUTED = RGBColor(100, 116, 139)   # #64748B slate gray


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


def _generate_chart_image(chart_data: Dict[str, Any], out_img: Path, light_theme: bool = False) -> Path:
    labels = chart_data.get("labels", ["Q1", "Q2", "Q3", "Q4"])
    values = chart_data.get("values", [100, 180, 290, 450])
    title = chart_data.get("title", "Projected Growth")

    fig, ax = plt.subplots(figsize=(6.5, 3.6), dpi=160)
    bg_hex = "#FAFAFA" if light_theme else "#0F172A"
    ax_hex = "#FFFFFF" if light_theme else "#1E293B"
    fg_hex = "#111827" if light_theme else "#F8FAFC"
    bar_hex = "#0F172A" if light_theme else "#10B981"
    fig.patch.set_facecolor(bg_hex)
    ax.set_facecolor(ax_hex)
    bars = ax.bar(labels, values, color=bar_hex, width=0.52)
    ax.set_title(title, color=fg_hex, fontsize=12, fontweight="bold", pad=12, loc="left")
    ax.tick_params(colors="#475569" if light_theme else "#CBD5E1", labelsize=9, length=0)
    ax.grid(False)
    for spine_name in ("top", "right", "left"):
        ax.spines[spine_name].set_visible(False)
    ax.spines["bottom"].set_color("#CBD5E1" if light_theme else "#334155")
    ax.set_yticks([])
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h, f"{h:,.0f}", ha="center", va="bottom", color=fg_hex, fontsize=9, fontweight="bold")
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
    theme: str = "editorial_light",
) -> Dict[str, Any]:
    """Create a polished, editable PPTX deck with non-repeating layouts, overflow detection, and charts/tables."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    safe = (filename or f"{deck_type}_{uuid.uuid4().hex[:6]}").rstrip(".pptx")
    out_path = settings.OUTPUTS_DIR / f"{safe}.pptx"

    light = theme == "editorial_light"
    bg_col = ED_BG if light else NAVY
    fg_col = ED_TEXT if light else WHITE
    sub_col = ED_MUTED if light else MUTED
    acc_col = ED_ACCENT if light else EMERALD
    div_col = ED_DIVIDER if light else EMERALD
    tbl_hdr_bg = NAVY if light else EMERALD
    tbl_hdr_fg = WHITE if light else NAVY
    tbl_row_bg = RGBColor(241, 245, 249) if light else SLATE

    prs = Presentation()
    prs.slide_width = PptInches(13.333)
    prs.slide_height = PptInches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Slide 1: Cover
    cover = prs.slides.add_slide(blank_layout)
    _set_slide_bg(cover, bg_col)

    accent = cover.shapes.add_shape(1, PptInches(0.8), PptInches(1.8), PptInches(0.10), PptInches(3.2))
    accent.fill.solid()
    accent.fill.fore_color.rgb = acc_col
    accent.line.fill.background()

    tb = cover.shapes.add_textbox(PptInches(1.2), PptInches(1.8), PptInches(11.0), PptInches(2.0))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = "Helvetica Neue"
    p.font.size = PptPt(38)
    p.font.bold = True
    p.font.color.rgb = fg_col

    sub_tb = cover.shapes.add_textbox(PptInches(1.2), PptInches(3.8), PptInches(10.5), PptInches(1.4))
    sub_tf = sub_tb.text_frame
    sub_tf.word_wrap = True
    sp = sub_tf.paragraphs[0]
    sp.text = subtitle
    sp.font.name = "Helvetica Neue"
    sp.font.size = PptPt(18)
    sp.font.color.rgb = sub_col

    footer_tb = cover.shapes.add_textbox(PptInches(1.2), PptInches(6.5), PptInches(10.5), PptInches(0.5))
    fp = footer_tb.text_frame.paragraphs[0]
    fp.text = f"V Business Intelligence  |  {deck_type.replace('_', ' ').title()}"
    fp.font.name = "Helvetica Neue"
    fp.font.size = PptPt(11)
    fp.font.color.rgb = acc_col if light else GOLD

    # Content Slides (non-repeating layout rotation)
    for idx, spec in enumerate(slides_spec, start=2):
        slide = prs.slides.add_slide(blank_layout)
        _set_slide_bg(slide, bg_col)

        hdr = slide.shapes.add_textbox(PptInches(0.8), PptInches(0.45), PptInches(11.7), PptInches(0.85))
        htf = hdr.text_frame
        htf.word_wrap = True
        hp = htf.paragraphs[0]
        hp.text = spec.get("title", f"Slide {idx}")
        hp.font.name = "Helvetica Neue"
        hp.font.size = PptPt(24)
        hp.font.bold = True
        hp.font.color.rgb = fg_col

        line = slide.shapes.add_shape(1, PptInches(0.8), PptInches(1.25), PptInches(11.7), PptInches(0.02))
        line.fill.solid()
        line.fill.fore_color.rgb = div_col
        line.line.fill.background()

        bullets = spec.get("bullets", [])
        table_data = spec.get("table")
        chart_data = spec.get("chart")
        layout_hint = spec.get("layout") or ("two_col" if idx % 2 == 0 and len(bullets) >= 2 else "bullets")

        if table_data and len(table_data) > 0:
            rows_n = len(table_data)
            cols_n = len(table_data[0])
            tbl_shape = slide.shapes.add_table(rows_n, cols_n, PptInches(0.8), PptInches(1.6), PptInches(11.7), PptInches(4.7))
            tbl = tbl_shape.table
            for r_i, row in enumerate(table_data):
                for c_i, val in enumerate(row):
                    cell = tbl.cell(r_i, c_i)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = tbl_row_bg if r_i > 0 else tbl_hdr_bg
                    cp = cell.text_frame.paragraphs[0]
                    cp.text = str(val)
                    cp.font.name = "Helvetica Neue"
                    cp.font.size = PptPt(13)
                    cp.font.bold = (r_i == 0)
                    cp.font.color.rgb = tbl_hdr_fg if r_i == 0 else fg_col
        elif chart_data:
            body_tb = slide.shapes.add_textbox(PptInches(0.8), PptInches(1.6), PptInches(5.5), PptInches(5.0))
            btf = body_tb.text_frame
            btf.word_wrap = True
            for b_i, b_text in enumerate(bullets[:6]):
                bp = btf.paragraphs[0] if b_i == 0 else btf.add_paragraph()
                bp.text = f"—  {b_text}"
                bp.font.name = "Helvetica Neue"
                bp.font.size = PptPt(15)
                bp.font.color.rgb = fg_col
                bp.space_after = PptPt(12)

            chart_img = settings.OUTPUTS_DIR / f"_tmp_chart_{uuid.uuid4().hex[:6]}.png"
            _generate_chart_image(chart_data, chart_img, light_theme=light)
            slide.shapes.add_picture(str(chart_img), PptInches(6.5), PptInches(1.65), width=PptInches(6.0))
            chart_img.unlink(missing_ok=True)
        elif layout_hint == "two_col" and len(bullets) >= 2:
            mid = (len(bullets) + 1) // 2
            for col_idx, chunk in enumerate((bullets[:mid], bullets[mid:])):
                left_x = 0.8 if col_idx == 0 else 6.85
                col_tb = slide.shapes.add_textbox(PptInches(left_x), PptInches(1.65), PptInches(5.6), PptInches(4.9))
                ctf = col_tb.text_frame
                ctf.word_wrap = True
                for b_i, b_text in enumerate(chunk[:5]):
                    bp = ctf.paragraphs[0] if b_i == 0 else ctf.add_paragraph()
                    bp.text = f"—  {b_text}"
                    bp.font.name = "Helvetica Neue"
                    bp.font.size = PptPt(16)
                    bp.font.color.rgb = fg_col
                    bp.space_after = PptPt(14)
        else:
            body_tb = slide.shapes.add_textbox(PptInches(0.8), PptInches(1.65), PptInches(11.7), PptInches(5.0))
            btf = body_tb.text_frame
            btf.word_wrap = True
            for b_i, b_text in enumerate(bullets[:7]):
                bp = btf.paragraphs[0] if b_i == 0 else btf.add_paragraph()
                bp.text = f"—  {b_text}"
                bp.font.name = "Helvetica Neue"
                bp.font.size = PptPt(17)
                bp.font.color.rgb = fg_col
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


def _fallback_pdf_from_pptx_or_docx(input_path: Path, pdf_path: Path) -> None:
    """Pure-Python offline PDF fallback using PyMuPDF when LibreOffice is not installed."""
    import fitz

    doc = fitz.open()
    ext = input_path.suffix.lower()
    if ext == ".pptx":
        prs = Presentation(str(input_path))
        for idx, slide in enumerate(prs.slides, start=1):
            page = doc.new_page(width=960, height=540)
            # Dark navy background matching deck theme
            page.draw_rect(fitz.Rect(0, 0, 960, 540), color=(0.06, 0.09, 0.16), fill=(0.06, 0.09, 0.16))
            y = 48
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for p in shape.text_frame.paragraphs:
                        txt = p.text.strip()
                        if not txt:
                            continue
                        fontsize = 20 if y < 90 else 13
                        color = (0.97, 0.98, 0.99) if y < 90 else (0.80, 0.85, 0.90)
                        rect = fitz.Rect(48, y, 912, y + 60)
                        page.insert_textbox(rect, txt, fontsize=fontsize, color=color, fontname="helv")
                        y += max(26, (len(txt) // 85 + 1) * 18)
                elif shape.has_table:
                    for row in shape.table.rows:
                        line = "  |  ".join(c.text.strip() for c in row.cells)
                        page.insert_textbox(fitz.Rect(48, y, 912, y + 30), line, fontsize=11, color=(0.9, 0.92, 0.95), fontname="helv")
                        y += 22
            page.insert_text((900, 520), str(idx), fontsize=10, color=(0.58, 0.64, 0.72))
    elif ext == ".docx":
        d = DocxDocument(str(input_path))
        page = doc.new_page(width=595, height=842)
        y = 50
        for para in d.paragraphs:
            txt = para.text.strip()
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
