import os
from pathlib import Path
from datetime import datetime

import pytest

import fitz

from ai_platform.core.extraction.pdf_extractor import PdfExtractor
from ai_platform.core.extraction.docx_extractor import DocxExtractor


def _make_pdf(tmp_path: Path, text: str) -> Path:
    pdf_path = tmp_path / "sample.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(pdf_path)
    return pdf_path


def test_pdf_extraction_roundtrip(tmp_path: Path):
    pdf_path = _make_pdf(tmp_path, "Hello PDF")
    extractor = PdfExtractor()

    text = extractor.extract_text(pdf_path)
    class _Meta:
        class _FileInfo:
            detected_file_type = "pdf"
        file_info = _FileInfo()

    pages = extractor.extract_pages(pdf_path, metadata=_Meta())
    meta = extractor.extract_metadata(pdf_path, metadata=_Meta())

    assert "Hello PDF" in text
    assert pages and "Hello PDF" in pages[0]
    assert meta.page_count == 1


def test_docx_extraction_with_fake_converter(monkeypatch, tmp_path: Path):
    extractor = DocxExtractor()
    docx_path = tmp_path / "sample.docx"
    docx_path.write_bytes(b"dummy docx placeholder")

    # Provide fake converter that generates a simple PDF so tests don't rely on external tooling.
    def fake_convert(doc_path: str):
        pdf_path = tmp_path / "converted.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "docx converted")
        doc.save(pdf_path)
        return str(pdf_path), True

    def fake_cleanup(path: str, is_temp: bool):
        if Path(path).exists():
            Path(path).unlink()

    monkeypatch.setattr(
        "ai_platform.core.extraction.docx_extractor.convert_doc_to_pdf_for_processing",
        fake_convert,
    )
    monkeypatch.setattr(
        "ai_platform.core.extraction.docx_extractor.cleanup_temp_file",
        fake_cleanup,
    )

    text = extractor.extract_text(docx_path)
    assert "docx converted" in text

    class _Meta:
        class _FileInfo:
            detected_file_type = "docx"
        file_info = _FileInfo()

    pages = extractor.extract_pages(docx_path, metadata=_Meta())
    assert pages and "docx converted" in pages[0]
