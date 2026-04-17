"""In-process LLM conversation context (no external cache service)."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

_memory_lock = asyncio.Lock()
_memory: Dict[str, Dict[str, Any]] = {}


def _conversation_storage_key(conversation_id: str) -> str:
    return f"llm:context:{conversation_id}"


class MessageRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    FUNCTION = "function"
    TOOL = "tool"


@dataclass
class ContextMessage:
    role: str
    content: str
    timestamp: str
    message_id: str
    tokens: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp,
            "message_id": self.message_id,
            "tokens": self.tokens,
            "metadata": self.metadata or {},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ContextMessage:
        return cls(
            role=data["role"],
            content=data["content"],
            timestamp=data["timestamp"],
            message_id=data["message_id"],
            tokens=data.get("tokens"),
            metadata=data.get("metadata"),
        )


@dataclass
class ConversationContext:
    conversation_id: str
    messages: List[ContextMessage] = field(default_factory=list)
    system_prompt: Optional[str] = None
    last_updated: Optional[str] = None
    total_tokens: int = 0
    metadata: Optional[Dict[str, Any]] = None
    active_filters: Optional[Dict[str, Any]] = None

    @property
    def message_count(self) -> int:
        return len(self.messages)

    def get(self, key: str, default: Any = None) -> Any:
        if key == "message_count":
            return self.message_count
        if key == "messages":
            return [m.to_dict() for m in self.messages]
        if hasattr(self, key):
            return getattr(self, key)
        return default

    def __getitem__(self, key: str) -> Any:
        if key == "message_count":
            return self.message_count
        if key == "messages":
            return [msg.to_dict() for msg in self.messages]
        if hasattr(self, key):
            return getattr(self, key)
        raise KeyError(f"'{key}' not found in ConversationContext")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "messages": [m.to_dict() for m in self.messages],
            "system_prompt": self.system_prompt,
            "last_updated": self.last_updated,
            "total_tokens": self.total_tokens,
            "metadata": self.metadata or {},
            "active_filters": self.active_filters or {},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ConversationContext:
        return cls(
            conversation_id=data["conversation_id"],
            messages=[ContextMessage.from_dict(m) for m in data.get("messages", [])],
            system_prompt=data.get("system_prompt"),
            last_updated=data.get("last_updated"),
            total_tokens=data.get("total_tokens", 0),
            metadata=data.get("metadata"),
            active_filters=data.get("active_filters"),
        )


class LLMContextService:
    """Conversation memory in-process (single worker / dev)."""

    def __init__(self, _unused_backend: Any = None) -> None:
        del _unused_backend
        self.max_context_pairs = 10

    async def initialize(self) -> bool:
        return True

    async def close(self) -> None:
        return None

    def _hash_content(self, content: str) -> str:
        return hashlib.md5(content.encode()).hexdigest()[:16]

    def _estimate_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    def _trim_context(self, context: ConversationContext) -> None:
        max_messages = self.max_context_pairs * 2
        if len(context.messages) > max_messages:
            context.messages = context.messages[-max_messages:]

    async def get_conversation_context(
        self,
        conversation_id: str,
        include_system_prompt: bool = True,
    ) -> Optional[ConversationContext]:
        del include_system_prompt
        key = _conversation_storage_key(conversation_id)
        async with _memory_lock:
            raw = _memory.get(key)
        if not raw:
            return None
        try:
            return ConversationContext.from_dict(raw)
        except Exception as exc:
            logger.warning("Failed to parse conversation context", extra={"error": str(exc)})
            return None

    async def update_conversation_context(
        self,
        conversation_id: str,
        user_message: str,
        assistant_response: str,
        system_prompt: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        try:
            context = await self.get_conversation_context(conversation_id)
            if not context:
                context = ConversationContext(
                    conversation_id=conversation_id,
                    messages=[],
                    system_prompt=system_prompt,
                    metadata=metadata or {},
                )
            if system_prompt:
                context.system_prompt = system_prompt
            ts = datetime.utcnow().isoformat()
            context.messages.extend(
                [
                    ContextMessage(
                        role=MessageRole.USER.value,
                        content=user_message,
                        timestamp=ts,
                        message_id=f"user_{self._hash_content(user_message)}_{ts}",
                        tokens=self._estimate_tokens(user_message),
                    ),
                    ContextMessage(
                        role=MessageRole.ASSISTANT.value,
                        content=assistant_response,
                        timestamp=ts,
                        message_id=f"assistant_{self._hash_content(assistant_response)}_{ts}",
                        tokens=self._estimate_tokens(assistant_response),
                    ),
                ]
            )
            self._trim_context(context)
            context.last_updated = ts
            context.total_tokens = sum((m.tokens or 0) for m in context.messages)
            key = _conversation_storage_key(conversation_id)
            async with _memory_lock:
                _memory[key] = context.to_dict()
            return True
        except Exception as exc:
            logger.error("update_conversation_context failed: %s", exc, exc_info=True)
            return False
