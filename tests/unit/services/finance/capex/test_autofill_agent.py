import json
import pytest

from ai_platform.autofill.agent import AutofillAgent
from ai_platform.core.document_ingestion.models import DocumentPayload, DocumentType, ExtractionMethod


class FakeLLMClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.requests = []

    async def execute(self, request):
        if not self._responses:
            raise AssertionError("No fake responses left for LLMClient.execute")
        response = self._responses.pop(0)
        self.requests.append(request)
        if callable(response):
            return response(request)
        return response


def _make_payload(text: str) -> DocumentPayload:
    return DocumentPayload(
        filename="test.txt",
        content_type="text/plain",
        raw_text=text,
        extraction_method=ExtractionMethod.UTF8_TEXT,
        document_type=DocumentType.TEXT,
    )


@pytest.mark.asyncio
async def test_autofill_agent_uses_schema_for_structured_fields():
    field_config = [
        {
            "field_id": "name",
            "type": "string",
            "source": "structured",
            "structured_paths": ["project_info.name"],
        },
        {
            "field_id": "total_cost",
            "type": "number",
            "source": "structured",
            "structured_paths": ["financial.total_cost"],
        },
    ]

    fake_client = FakeLLMClient([
        {
            "success": True,
            "parsed": {
                "project_info": {"name": "Runway Expansion"},
                "financial": {"total_cost": 123.45},
            },
        }
    ])

    agent = AutofillAgent(llm_client=fake_client, field_config=field_config)

    result = await agent.run(documents=[_make_payload("dummy")], target_fields=["name", "total_cost"])

    request = fake_client.requests[0]
    assert request.schema == {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object",
        "properties": {
            "name": {"type": ["string", "null"]},
            "total_cost": {"type": ["number", "string", "null"]},
        },
        "additionalProperties": True,
    }

    assert result.fields["name"].value == "Runway Expansion"
    assert result.fields["total_cost"].value == 123.45


@pytest.mark.asyncio
async def test_autofill_agent_extracts_parsed_fallback_from_content():
    field_config = [
        {
            "field_id": "name",
            "type": "string",
            "source": "structured",
            "structured_paths": ["project_info.name"],
        },
    ]

    payload = {
        "project_info": {"name": "Terminal Upgrade"},
    }

    fake_client = FakeLLMClient([
        {
            "success": True,
            "content": json.dumps(payload),
        }
    ])

    agent = AutofillAgent(llm_client=fake_client, field_config=field_config)

    result = await agent.run(documents=[_make_payload("dummy")], target_fields=["name"])

    assert result.fields["name"].value == "Terminal Upgrade"


@pytest.mark.asyncio
async def test_autofill_agent_runs_narrative_enrichment_with_schema():
    field_config = [
        {
            "field_id": "name",
            "type": "string",
            "source": "structured",
            "structured_paths": ["project_info.name"],
        },
        {
            "field_id": "description",
            "type": "string",
            "source": "narrative",
            "structured_paths": [],
            "narrative_key": "project_description",
        },
    ]

    fake_client = FakeLLMClient([
        {
            "success": True,
            "parsed": {"project_info": {"name": "Runway"}},
        },
        {
            "success": True,
            "parsed": {"project_description": "Upgrade the runway lighting"},
        },
    ])

    agent = AutofillAgent(llm_client=fake_client, field_config=field_config)

    result = await agent.run(documents=[_make_payload("dummy")], target_fields=["name", "description"])

    assert len(fake_client.requests) == 2
    narrative_request = fake_client.requests[1]
    assert narrative_request.schema == {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object",
        "properties": {
            "project_description": {"type": ["string", "null"]},
        },
        "additionalProperties": True,
    }
    assert result.fields["description"].value == "Upgrade the runway lighting"
