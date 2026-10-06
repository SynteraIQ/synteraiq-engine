"""Shared type definitions for the LLM gateway."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Union, Literal


class ModelCapability(Enum):
    CHAT = "chat"
    COMPLETION = "completion"
    EMBEDDING = "embedding"
    FUNCTION_CALLING = "function_calling"
    VISION = "vision"
    STREAMING = "streaming"


class ModelSize(Enum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


Role = Literal["system", "user", "assistant"]


@dataclass
class FunctionCall:
    """Structured function call with optional validation."""

    name: str
    arguments: Dict[str, Any]

    def validate(self, function_schema: Optional[Dict] = None) -> bool:
        if not function_schema:
            return True
        # TODO: Add JSON schema validation when function schemas are provided.
        return True


@dataclass
class LLMMessage:
    role: Role
    content: str
    name: Optional[str] = None
    function_call: Optional[FunctionCall] = None


@dataclass
class LLMRequest:
    """Normalised request payload passed to providers."""

    prompt: Optional[str] = None
    messages: Optional[List[LLMMessage]] = None
    model: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    top_p: float = 1.0
    stop: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    functions: Optional[List[Dict[str, Any]]] = None
    response_format: Optional[Dict[str, Any]] = None
    task: Optional[str] = None
    priority: Optional[str] = None
    input_char_count: int = 0
    compliance_hint: Optional[str] = None
    stream: bool = False
    user_id: Optional[str] = None
    request_id: Optional[str] = None

    # Tool usage control - allows LLM to decide whether to use tools
    tool_choice: str = "auto"  # "auto" | "none" | "required"

    # Response mode - controls whether to allow natural text responses or enforce structure
    response_mode: str = "auto"  # "natural" | "structured" | "auto"

    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_messages(self) -> List[LLMMessage]:
        messages: List[LLMMessage] = []
        if self.system_prompt:
            messages.append(LLMMessage(role="system", content=self.system_prompt))
        if self.messages:
            messages.extend(self.messages)
        elif self.prompt:
            messages.append(LLMMessage(role="user", content=self.prompt))
        return messages


@dataclass
class LLMResponse:
    """Standardised response returned by providers."""

    content: str
    model: str
    provider: str
    usage: Dict[str, int] = field(default_factory=dict)
    response_time: float = 0.0
    finish_reason: Optional[str] = None
    function_call: Optional[FunctionCall] = None
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    cost_usd: float = 0.0
    cached: bool = False

    @property
    def total_tokens(self) -> int:
        return self.usage.get(
            "total_tokens",
            self.usage.get("prompt", 0) + self.usage.get("completion", 0),
        )

    @property
    def is_complete(self) -> bool:
        return self.finish_reason in (None, "stop")


@dataclass
class LLMExecutorRequest:
    """Request from orchestrator's LLMExecutor."""

    task_type: str
    prompt: Optional[str] = None
    system_prompt: Optional[str] = None
    template_name: Optional[str] = None
    template_vars: Optional[Dict[str, Any]] = None
    context: Optional[Dict[str, Any]] = None
    conversation_id: Optional[str] = None
    user_id: Optional[str] = None
    output_format: Optional[Any] = None  # typically OutputFormat from parser.base
    schema: Optional[Dict[str, Any]] = None
    functions: Optional[List[Dict[str, Any]]] = None
    max_cost: Optional[float] = None
    max_latency_ms: Optional[int] = None
    cache_enabled: bool = True
    stream: bool = False
    compliance_hint: Optional[str] = None


__all__ = [
    "ModelCapability",
    "ModelSize",
    "Role",
    "FunctionCall",
    "LLMMessage",
    "LLMRequest",
    "LLMResponse",
    "LLMExecutorRequest",
]
