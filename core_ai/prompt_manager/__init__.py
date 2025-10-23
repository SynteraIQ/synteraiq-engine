"""
Prompt Manager Module

Comprehensive prompt template management system with local storage.
"""

# Import all core classes directly
from .base_prompt_manager import BasePromptManager, PromptTemplate, PromptStatus, PromptMetrics
from .local_storage.local_storage_manager import LocalStoragePromptManager

# Import registry and functions
from .registry import PromptManagerRegistry
from .registry import get_prompt_manager, create_prompt_manager, set_default_prompt_manager
from .registry import register_prompt_manager_type, create_prompt, get_prompt, format_prompt, list_prompts

# Initialize default local storage manager
create_prompt_manager("default", "local", storage_dir="prompt_storage")

__all__ = [
    # Core classes
    "BasePromptManager",
    "PromptTemplate", 
    "PromptStatus",
    "PromptMetrics",
    
    # Implementations
    "LocalStoragePromptManager",
    
    # Registry
    "PromptManagerRegistry",
    
    # Convenience functions
    "get_prompt_manager",
    "create_prompt_manager", 
    "set_default_prompt_manager",
    "register_prompt_manager_type",
    "create_prompt",
    "get_prompt",
    "format_prompt",
    "list_prompts"
]
