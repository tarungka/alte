# tests/server/test_extraction.py
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter

from alte_server.services.extraction import ExtractionError, extract_text


def test_extract_txt(tmp_path: Path):
    p = tmp_path / "note.txt"
    p.write_text("plain text body")
    assert extract_text(str(p), "text/plain") == "plain text body"


def test_extract_md(tmp_path: Path):
    p = tmp_path / "note.md"
    p.write_text("# Title\n\nbody")
    assert "body" in extract_text(str(p), "text/markdown")


def test_extract_docx(tmp_path: Path):
    p = tmp_path / "note.docx"
    doc = Document()
    doc.add_paragraph("first para")
    doc.add_paragraph("second para")
    doc.save(str(p))
    out = extract_text(str(p), None)
    assert "first para" in out and "second para" in out


def test_extract_pdf(tmp_path: Path):
    p = tmp_path / "note.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with open(p, "wb") as f:
        writer.write(f)
    # blank page extracts to empty string, but must not raise
    assert extract_text(str(p), "application/pdf") == ""


def test_unsupported_extension(tmp_path: Path):
    p = tmp_path / "note.xyz"
    p.write_text("x")
    with pytest.raises(ExtractionError):
        extract_text(str(p), None)
