import io
from pathlib import Path

import pytest

xlsx = pytest.importorskip("openpyxl")
pptx = pytest.importorskip("pptx")

from fastapi import UploadFile

from ai_platform.core.document_ingestion.strategies.excel_strategy import ExcelExtractionStrategy
from ai_platform.core.document_ingestion.strategies.powerpoint_strategy import PowerPointExtractionStrategy


def make_xlsx_bytes():
    wb = xlsx.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Name", "Amount"])
    ws.append(["Test", 123])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_pptx_bytes():
    prs = pptx.Presentation()
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    slide.shapes.title.text = "Hello PPT"
    slide.placeholders[1].text = "Body text"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_excel_strategy_extracts_text(tmp_path: Path):
    content = make_xlsx_bytes()
    upload = UploadFile(filename="sample.xlsx", file=io.BytesIO(content), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    strategy = ExcelExtractionStrategy()
    result = strategy.extract(upload, content)
    assert result is not None
    assert "Sheet: Sheet1" in result.text
    assert "Test" in result.text


def test_powerpoint_strategy_extracts_text(tmp_path: Path):
    content = make_pptx_bytes()
    upload = UploadFile(filename="sample.pptx", file=io.BytesIO(content), content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation")
    strategy = PowerPointExtractionStrategy()
    result = strategy.extract(upload, content)
    assert result is not None
    assert "Hello PPT" in result.text
    assert "Body text" in result.text
