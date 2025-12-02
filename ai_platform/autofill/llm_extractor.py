from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ai_platform.llm_gateway.simple_client import SimpleLLMClient
from ai_platform.llm_gateway.types import LLMRequest


@dataclass
class FieldSpec:
    field_id: str
    description: str
    type: str = "string"


class AutofillLLMExtractor:
    """
    LLM-only extractor for autofill. Converts document text to a structured JSON payload
    according to provided field specs. No RAG/vector dependency.
    """

    def __init__(self, llm_client: SimpleLLMClient, fields: List[FieldSpec]):
        if not llm_client:
            raise ValueError("llm_client is required")
        if not fields:
            raise ValueError("At least one field spec is required")
        self.llm_client = llm_client
        self.fields = fields

    def _build_prompt(self, text: str) -> str:
        field_lines = []
        for field in self.fields:
            field_lines.append(
                f'- "{field.field_id}" ({field.type}): {field.description}'
            )
        field_spec_str = "\n".join(field_lines)
        return (
            "You are a precise data extractor for business documents.\n"
            "Extract the following fields and return ONLY a JSON object with those keys.\n"
            f"{field_spec_str}\n\n"
            "Guidelines:\n"
            "- If a value is missing, use null.\n"
            "- Do not include extra keys.\n"
            "- Return a single JSON object, no markdown.\n\n"
            "Document:\n"
            f"{text}"
        )

    async def extract(self, text: str, *, model: Optional[str] = None) -> Dict[str, Any]:
        prompt = self._build_prompt(text)
        request = LLMRequest(
            prompt=prompt,
            model=model,
            response_format={"type": "json_object"},
        )
        response = await self.llm_client.complete(request)

        try:
            payload = json.loads(response.content)
        except Exception as exc:
            raise ValueError(f"Failed to parse LLM JSON: {exc}") from exc

        # Normalize: ensure only expected keys exist
        expected_ids = {f.field_id for f in self.fields}
        return {k: payload.get(k) for k in expected_ids}
