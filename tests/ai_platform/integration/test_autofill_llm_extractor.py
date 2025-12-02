import pytest

from ai_platform.autofill.llm_extractor import AutofillLLMExtractor, FieldSpec
from ai_platform.llm_gateway.simple_client import SimpleLLMClient
from ai_platform.llm_gateway.provider_base import BaseLLMProvider
from ai_platform.llm_gateway.types import LLMRequest, LLMResponse


class DummyJSONProvider(BaseLLMProvider):
    def __init__(self):
        super().__init__(api_key="dummy", config={"pricing": {}})
        self.name = "openai"

    @property
    def is_healthy(self):
        return True

    async def chat(self, request: LLMRequest) -> LLMResponse:
        # Return a fixed JSON string regardless of prompt
        content = '{"project_name":"Project X","budget":1200000,"currency":"USD"}'
        return LLMResponse(
            content=content,
            model=request.model or "dummy-model",
            provider=self.name,
            usage={"prompt": 1, "completion": 1},
            finish_reason="stop",
        )


@pytest.mark.asyncio
async def test_autofill_llm_extractor_returns_expected_fields():
    client = SimpleLLMClient(provider="openai", provider_override=DummyJSONProvider())
    extractor = AutofillLLMExtractor(
        llm_client=client,
        fields=[
            FieldSpec("project_name", "Name of the project"),
            FieldSpec("budget", "Total budget in USD", type="number"),
            FieldSpec("currency", "Currency code"),
        ],
    )

    result = await extractor.extract("dummy text")
    assert result["project_name"] == "Project X"
    assert result["budget"] == 1200000
    assert result["currency"] == "USD"
