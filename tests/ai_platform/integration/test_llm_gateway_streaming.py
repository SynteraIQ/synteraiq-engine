import pytest

from ai_platform.llm_gateway.provider_base import BaseLLMProvider
from ai_platform.llm_gateway.router import IntelligentRouter, RoutingCriteria, TaskType
from ai_platform.llm_gateway.types import LLMRequest


class DummyStreamingProvider(BaseLLMProvider):
    """Minimal streaming provider for offline router integration tests."""

    def __init__(self):
        super().__init__(api_key="dummy", config={"pricing": {}})
        self.name = "openai"

    @property
    def is_healthy(self) -> bool:
        return True

    async def stream(self, request):
        text = request.prompt or request.messages[0].content
        # Emit two chunks to simulate streaming
        yield text[: len(text) // 2] or text
        if len(text) > 1:
            yield text[len(text) // 2 :]


@pytest.mark.asyncio
async def test_router_streaming_with_dummy_provider():
    provider = DummyStreamingProvider()
    router = IntelligentRouter({"openai": provider})

    criteria = RoutingCriteria(
        task_type=TaskType.GENERATION,
        context_length=10,
        streaming_required=True,
    )
    llm_request = LLMRequest(prompt="streaming!")

    chunks = []
    async for chunk in router.stream(criteria, llm_request):
        chunks.append(chunk)

    assert "".join(chunks) == "streaming!"
