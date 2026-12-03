from dataclasses import dataclass
from typing import List

from core.config import settings
from document_processing.extractor import ExtractedDocument


@dataclass
class TextChunk:
    chunk_id: str
    doc_id: str
    filename: str
    category: str
    page_number: int
    chunk_index: int
    text: str


def chunk_text(text: str, chunk_size: int = settings.CHUNK_SIZE_CHARS, overlap: int = settings.CHUNK_OVERLAP_CHARS) -> List[str]:
    """Split text into overlapping chunks preferring paragraph or sentence boundaries."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            # Try to break on double newline, newline, or period
            for sep in ("\n\n", "\n", ". ", " "):
                pos = text.rfind(sep, start + int(chunk_size * 0.5), end)
                if pos != -1:
                    end = pos + len(sep)
                    break
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_document(doc: ExtractedDocument, doc_id: str, category: str = "general") -> List[TextChunk]:
    all_chunks: List[TextChunk] = []
    idx = 0
    for page in doc.pages:
        pieces = chunk_text(page.text)
        for piece in pieces:
            all_chunks.append(
                TextChunk(
                    chunk_id=f"{doc_id}_c{idx}",
                    doc_id=doc_id,
                    filename=doc.filename,
                    category=category,
                    page_number=page.page_number,
                    chunk_index=idx,
                    text=piece,
                )
            )
            idx += 1
    return all_chunks
