import pytest

from ai_platform.llm_gateway.simple_client import SimpleLLMClient
from ai_platform.llm_gateway.provider_base import BaseLLMProvider
from ai_platform.llm_gateway.types import LLMRequest, LLMResponse


class DummyProvider(BaseLLMProvider):
    def __init__(self):
        super().__init__(api_key="dummy", config={"pricing": {}})
        self.name = "openai"

    @property
    def is_healthy(self) -> bool:
        return True

    async def chat(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            content=f"echo:{request.prompt}",
            model=request.model or "dummy-model",
            provider=self.name,
            usage={"prompt": 1, "completion": 1},
            finish_reason="stop",
        )

    async def stream(self, request: LLMRequest):
        yield f"echo:{request.prompt}"


@pytest.mark.asyncio
async def test_simple_client_complete_with_dummy_provider():
    client = SimpleLLMClient(provider="openai", provider_override=DummyProvider())
    resp = await client.complete(LLMRequest(prompt="hi"))
    assert resp.content == "echo:hi"
    assert resp.provider == "openai"


@pytest.mark.asyncio
async def test_simple_client_stream_with_dummy_provider():
    client = SimpleLLMClient(provider="openai", provider_override=DummyProvider())
    chunks = []
    async for chunk in client.stream(LLMRequest(prompt="hi")):
        chunks.append(chunk)
    assert "".join(chunks) == "echo:hi"
