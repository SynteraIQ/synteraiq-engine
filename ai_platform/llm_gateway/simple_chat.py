"""
Lightweight chat helper that uses SimpleLLMClient with optional tools/function-calling.

Designed for general chat UX without router/cache layers. Tools are opt-in;
structured output is only requested when functions or response_format are provided.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, AsyncIterable

from ai_platform.llm_gateway.simple_client import SimpleLLMClient
from ai_platform.llm_gateway.types import LLMRequest


DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful assistant. Be concise. "
    "If the user request is unclear, ask one clarifying question. "
    "Do not fabricate data; if you don't know, say so briefly."
)


@dataclass
class ChatTurn:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class SimpleChatRequest:
    messages: List[ChatTurn]
    system_prompt: Optional[str] = None
    tools: Optional[List[Dict[str, Any]]] = None  # OpenAI/Claude-style function schemas
    model: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    stream: bool = False
    response_format: Optional[Dict[str, Any]] = None  # e.g., {"type": "json_object"}
    metadata: Dict[str, Any] = field(default_factory=dict)


def build_llm_request(req: SimpleChatRequest) -> LLMRequest:
    system = req.system_prompt or DEFAULT_SYSTEM_PROMPT
    messages = [{"role": t.role, "content": t.content} for t in req.messages]
    return LLMRequest(
        messages=messages,
        system_prompt=system,
        model=req.model,
        temperature=req.temperature,
        max_tokens=req.max_tokens,
        functions=req.tools,
        response_format=req.response_format,
        stream=req.stream,
        metadata=req.metadata,
    )


async def simple_chat(
    client: SimpleLLMClient,
    req: SimpleChatRequest,
) -> str:
    """One-shot chat (non-streaming)."""
    llm_req = build_llm_request(req)
    response = await client.complete(llm_req)
    return response.content


async def simple_chat_stream(
    client: SimpleLLMClient,
    req: SimpleChatRequest,
) -> AsyncIterable[str]:
    """Streaming chat."""
    llm_req = build_llm_request(SimpleChatRequest(**{**req.__dict__, "stream": True}))
    async for chunk in client.stream(llm_req):
        yield chunk
