"""
Assistant Engine - AI Assistant Framework

Provides infrastructure for building and managing AI assistants.
"""

from .finance import CapExAssistant, OpExAssistant
from .framework import (
    AssistantRequest,
    AssistantResponse,
    AssistantType,
    BaseAssistant,
    get_engine,
    register_assistant,
)

__all__ = [
    "BaseAssistant",
    "AssistantType",
    "AssistantRequest",
    "AssistantResponse",
    "get_engine",
    "register_assistant",
    "CapExAssistant",
    "OpExAssistant",
]
