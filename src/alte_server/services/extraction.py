# src/alte_server/services/extraction.py
from pathlib import Path


class ExtractionError(Exception):
    pass


def _extract_txt(path: str) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace").strip()


def _extract_pdf(path: str) -> str:
    from pypdf import PdfReader

    reader = PdfReader(path)
    parts = [(page.extract_text() or "") for page in reader.pages]
    return "\n\n".join(p.strip() for p in parts if p.strip()).strip()


def _extract_docx(path: str) -> str:
    from docx import Document

    doc = Document(path)
    return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()


def extract_text(path: str, mime_type: str | None) -> str:
    ext = Path(path).suffix.lower()
    if ext in {".txt", ".md", ".markdown"}:
        return _extract_txt(path)
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext == ".docx":
        return _extract_docx(path)
    raise ExtractionError(f"Unsupported file type: {ext or mime_type or 'unknown'}")
