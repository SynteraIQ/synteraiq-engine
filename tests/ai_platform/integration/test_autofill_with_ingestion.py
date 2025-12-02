import io
from pathlib import Path
from datetime import datetime

import pytest

import fitz
import openpyxl
import pptx

from ai_platform.autofill.agent import AutofillAgent
from ai_platform.core.document_ingestion.models import DocumentPayload, DocumentType, ExtractionMethod
from ai_platform.llm_gateway.simple_client import SimpleLLMClient
from ai_platform.llm_gateway.provider_base import BaseLLMProvider
from ai_platform.llm_gateway.types import LLMRequest, LLMResponse, FunctionCall


class DummyJSONProvider(BaseLLMProvider):
    def __init__(self):
        super().__init__(api_key="dummy", config={"pricing": {}})
        self.name = "openai"

    @property
    def is_healthy(self):
        return True

    async def chat(self, request: LLMRequest) -> LLMResponse:
        # Simulate function-calling args to match the expected schema
        payload = {
            "project_info": {"name": "Ingested Test"},
            "financial": {"total_cost": 1234.0, "currency": "USD"},
        }
        return LLMResponse(
            content="",
            model="dummy",
            provider=self.name,
            usage={},
            finish_reason="stop",
            function_call=FunctionCall(name="extract_proposal_fields", arguments=payload),
        )


def make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_xlsx_bytes():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Name", "Cost", "Currency"])
    ws.append(["Ingested Test", 1234, "USD"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_pptx_bytes():
    prs = pptx.Presentation()
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    slide.shapes.title.text = "Ingested Test"
    slide.placeholders[1].text = "Cost: 1234 USD"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _payload_from_bytes(filename: str, doc_type: DocumentType) -> DocumentPayload:
    # For this test we bypass actual extraction and provide stub text content per type.
    if doc_type == DocumentType.PDF:
        text = "Ingested Test cost 1234 USD"
    elif doc_type == DocumentType.XLSX:
        text = "Name: Ingested Test\nCost: 1234\nCurrency: USD"
    elif doc_type == DocumentType.PPTX:
        text = "Slide title: Ingested Test\nBody: Cost 1234 USD"
    else:
        text = "Ingested Test"

    # Ensure text meets Autofill validation thresholds (>50 chars and >10 words)
    if len(text) < 60 or len(text.split()) < 12:
        text = (text + " ") * 12

    return DocumentPayload(
        filename=filename,
        content_type="application/octet-stream",
        raw_text=text,
        extraction_method=ExtractionMethod.UTF8_TEXT,
        document_type=doc_type,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "builder,filename,doc_type",
    [
        (lambda: make_pdf_bytes("Ingested Test cost 1234 USD"), "sample.pdf", DocumentType.PDF),
        (make_xlsx_bytes, "sample.xlsx", DocumentType.XLSX),
        (make_pptx_bytes, "sample.pptx", DocumentType.PPTX),
    ],
)
async def test_autofill_runs_with_various_ingested_types(builder, filename, doc_type):
    # Note: we bypass real ingestion here; focus is on Autofill handling multiple doc payloads
    builder()  # create bytes to ensure builders don't break, but we use stubbed text below
    payload = _payload_from_bytes(filename, doc_type)

    client = SimpleLLMClient(provider="openai", provider_override=DummyJSONProvider())
    agent = AutofillAgent(llm_client=client, field_config=[
        {"field_id": "name", "type": "string", "structured_paths": ["project_info.name"], "source": "structured"},
        {"field_id": "total_cost", "type": "number", "structured_paths": ["financial.total_cost"], "source": "structured"},
        {"field_id": "currency", "type": "string", "structured_paths": ["financial.currency"], "source": "structured"},
    ])

    result = await agent.run(documents=[payload], target_fields=["name", "total_cost", "currency"])
    assert result.fields["name"].value == "Ingested Test"
    assert result.fields["total_cost"].value == 1234.0
    assert result.fields["currency"].value == "USD"
