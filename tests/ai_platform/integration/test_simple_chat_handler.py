import pytest

from ai_platform.llm_gateway.simple_client import SimpleLLMClient
from ai_platform.llm_gateway.simple_chat import (
    SimpleChatRequest,
    ChatTurn,
    simple_chat,
    simple_chat_stream,
)
from ai_platform.llm_gateway.provider_base import BaseLLMProvider
from ai_platform.llm_gateway.types import LLMRequest, LLMResponse


class RecordingProvider(BaseLLMProvider):
    def __init__(self):
        super().__init__(api_key="dummy", config={"pricing": {}})
        self.name = "openai"
        self.last_request: LLMRequest | None = None

    @property
    def is_healthy(self):
        return True

    async def chat(self, request: LLMRequest) -> LLMResponse:
        self.last_request = request
        first_message = request.messages[0] if request.messages else None
        content = first_message.content if hasattr(first_message, "content") else first_message.get("content", "") if isinstance(first_message, dict) else ""
        return LLMResponse(
            content="echo:" + content,
            model=request.model or "dummy",
            provider=self.name,
            usage={},
            finish_reason="stop",
        )

    async def stream(self, request: LLMRequest):
        self.last_request = request
        yield "chunk1"
        yield "chunk2"


@pytest.mark.asyncio
async def test_simple_chat_non_streaming_records_system_prompt_and_tools():
    provider = RecordingProvider()
    client = SimpleLLMClient(provider="openai", provider_override=provider)

    tools = [{"name": "get_proposal", "description": "Fetch proposal by id", "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}]

    req = SimpleChatRequest(
        messages=[ChatTurn(role="user", content="hi")],
        system_prompt="You are a test assistant",
        tools=tools,
        model="gpt-test",
        temperature=0.5,
    )
    resp_text = await simple_chat(client, req)

    assert resp_text.startswith("echo:")
    assert provider.last_request is not None
    assert provider.last_request.system_prompt == "You are a test assistant"
    assert provider.last_request.functions == tools
    assert provider.last_request.model == "gpt-test"


@pytest.mark.asyncio
async def test_simple_chat_stream_yields_chunks():
    provider = RecordingProvider()
    client = SimpleLLMClient(provider="openai", provider_override=provider)

    req = SimpleChatRequest(
        messages=[ChatTurn(role="user", content="hi")],
        stream=True,
    )
    chunks = []
    async for chunk in simple_chat_stream(client, req):
        chunks.append(chunk)

    assert "".join(chunks) == "chunk1chunk2"
    assert provider.last_request is not None
    assert provider.last_request.stream is True
