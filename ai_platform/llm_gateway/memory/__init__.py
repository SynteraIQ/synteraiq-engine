"""
Memory Management System for LLM

Handles conversation history, context optimization, and semantic memory.
"""

from .conversation_memory import ConversationMemory, MessageRole
from .context_manager import ContextManager
from .vector_memory import VectorMemory
from .persistence import MemoryPersistence as PersistentStorage

# Alias for compatibility
MemoryManager = ConversationMemory

__all__ = [
    "ConversationMemory",
    "MessageRole",
    "ContextManager",
    "VectorMemory",
    "PersistentStorage",
    "MemoryManager",
]