import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import List

import fitz  # PyMuPDF
import openpyxl
import pandas as pd
import pytesseract
from docx import Document as DocxDocument
from PIL import Image


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx"}


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    ocr_used: bool = False


@dataclass
class ExtractedDocument:
    filename: str
    filepath: str
    file_hash: str
    file_type: str
    pages: List[ExtractedPage]
    ocr_used: bool = False


def compute_file_hash(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_pdf(filepath: Path) -> List[ExtractedPage]:
    pages: List[ExtractedPage] = []
    with fitz.open(str(filepath)) as doc:
        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            ocr_used = False
            if len(text) < 40:
                # Scanned page fallback: render at 200 DPI and run Tesseract OCR
                try:
                    pix = page.get_pixmap(dpi=200)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = pytesseract.image_to_string(img).strip()
                    if len(ocr_text) > len(text):
                        text = ocr_text
                        ocr_used = True
                except Exception:
                    pass
            if text:
                pages.append(ExtractedPage(page_number=idx, text=text, ocr_used=ocr_used))
    return pages


def extract_docx(filepath: Path) -> List[ExtractedPage]:
    doc = DocxDocument(str(filepath))
    parts: List[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_txt:
                parts.append(row_txt)
    full_text = "\n".join(parts)
    return [ExtractedPage(page_number=1, text=full_text)] if full_text else []


def extract_text_or_md(filepath: Path) -> List[ExtractedPage]:
    text = filepath.read_text(encoding="utf-8", errors="replace").strip()
    return [ExtractedPage(page_number=1, text=text)] if text else []


def extract_csv(filepath: Path) -> List[ExtractedPage]:
    df = pd.read_csv(filepath)
    summary = f"Columns: {', '.join(map(str, df.columns))}\nRows: {len(df)}\n\n"
    summary += df.head(200).to_string(index=False)
    return [ExtractedPage(page_number=1, text=summary)]


def extract_xlsx(filepath: Path) -> List[ExtractedPage]:
    wb = openpyxl.load_workbook(filepath, data_only=True)
    pages: List[ExtractedPage] = []
    for idx, sheet_name in enumerate(wb.sheetnames, start=1):
        ws = wb[sheet_name]
        rows = []
        for row in ws.iter_rows(values_only=True):
            vals = [str(v) if v is not None else "" for v in row]
            if any(vals):
                rows.append(" | ".join(vals))
        if rows:
            pages.append(ExtractedPage(page_number=idx, text=f"[Sheet: {sheet_name}]\n" + "\n".join(rows[:300])))
    return pages


def extract_document(filepath: Path) -> ExtractedDocument:
    ext = filepath.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file format: {ext}")

    file_hash = compute_file_hash(filepath)
    if ext == ".pdf":
        pages = extract_pdf(filepath)
    elif ext == ".docx":
        pages = extract_docx(filepath)
    elif ext in (".txt", ".md"):
        pages = extract_text_or_md(filepath)
    elif ext == ".csv":
        pages = extract_csv(filepath)
    elif ext == ".xlsx":
        pages = extract_xlsx(filepath)
    else:
        pages = []

    any_ocr = any(p.ocr_used for p in pages)
    return ExtractedDocument(
        filename=filepath.name,
        filepath=str(filepath.resolve()),
        file_hash=file_hash,
        file_type=ext.lstrip("."),
        pages=pages,
        ocr_used=any_ocr,
    )
