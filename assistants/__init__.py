"""
Assistant Engine - AI Assistant Framework

Provides infrastructure for building and managing AI assistants.
"""

from .core import (
    BaseAssistant,
    AssistantType,
    AssistantRequest,
    AssistantResponse,
    get_engine,
    register_assistant
)

from .finance import CapExAssistant, OpExAssistant

__all__ = [
    'BaseAssistant',
    'AssistantType',
    'AssistantRequest',
    'AssistantResponse',
    'get_engine',
    'register_assistant',
    'CapExAssistant',
    'OpExAssistant'
]