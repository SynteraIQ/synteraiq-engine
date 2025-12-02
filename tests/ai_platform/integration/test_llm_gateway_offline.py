import pytest

from ai_platform.llm_gateway.provider_base import BaseLLMProvider
from ai_platform.llm_gateway.router import IntelligentRouter, RoutingCriteria, TaskType
from ai_platform.llm_gateway.types import LLMRequest, LLMResponse


class DummyProvider(BaseLLMProvider):
    """Minimal provider for offline router integration tests."""

    def __init__(self):
        super().__init__(api_key="dummy", config={"pricing": {}})
        # Name must align with PROVIDER_CAPABILITIES provider_name to satisfy router
        self.name = "openai"

    async def chat(self, request):
        content = f"echo:{request.prompt or request.messages[0].content}"
        return LLMResponse(
            content=content,
            model=request.model or "dummy-model",
            provider=self.name,
            usage={"prompt": 1, "completion": 1},
            finish_reason="stop",
        )

    async def stream(self, request):
        # Yield the echoed content as a single chunk for streaming tests
        yield f"echo:{request.prompt or request.messages[0].content}"

    @property
    def is_healthy(self) -> bool:
        return True

    async def _complete_impl(self, request: LLMRequest) -> LLMResponse:
        content = f"echo:{request.prompt or request.messages[0].content}"
        return LLMResponse(
            content=content,
            model=request.model or "dummy-model",
            provider=self.name,
            usage={"prompt": 1, "completion": 1},
            finish_reason="stop",
        )

    async def health_check(self) -> bool:
        return True


@pytest.mark.asyncio
async def test_router_with_dummy_provider_offline():
    provider = DummyProvider()
    router = IntelligentRouter({"openai": provider})

    criteria = RoutingCriteria(
        task_type=TaskType.GENERATION,
        context_length=10,
    )
    llm_request = LLMRequest(prompt="hello")

    response = await router.chat(criteria, llm_request)

    assert response.content == "echo:hello"
    assert response.provider == "openai"
    assert response.model == "gpt-4o"
