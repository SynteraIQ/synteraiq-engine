"""AI Platform LLM Gateway (simple chat + autofill stack)."""

from __future__ import annotations

__all__ = [
    "ChatSimpleGateway",
    "create_chat_llm_client",
]


def __getattr__(name: str):
    if name == "ChatSimpleGateway":
        from .chat_simple_client import ChatSimpleGateway

        return ChatSimpleGateway
    if name == "create_chat_llm_client":
        from .chat_simple_client import create_chat_llm_client

        return create_chat_llm_client
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
