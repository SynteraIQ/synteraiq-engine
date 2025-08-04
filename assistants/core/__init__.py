"""
SynteraIQ Assistant Engine

Extensible framework for domain-specific AI assistants
"""

from .base_assistant import (
    BaseAssistant,
    AssistantEngine,
    AssistantType,
    FieldType,
    AssistantField,
    AssistantRequest,
    AssistantResponse,
    AssistantSuggestion,
    get_engine
)

__all__ = [
    "BaseAssistant",
    "AssistantEngine", 
    "AssistantType",
    "FieldType",
    "AssistantField",
    "AssistantRequest",
    "AssistantResponse",
    "AssistantSuggestion",
    "get_engine"
]