"""
Prompt Manager Registry

Central registry for managing different prompt manager implementations.
"""

from typing import Dict, Optional, Type, Any
from .base_prompt_manager import BasePromptManager
from .local_storage.local_storage_manager import LocalStoragePromptManager


class PromptManagerRegistry:
    """
    Registry for prompt manager instances and types
    """
    
    def __init__(self):
        self._managers: Dict[str, BasePromptManager] = {}
        self._manager_types: Dict[str, Type[BasePromptManager]] = {
            "local": LocalStoragePromptManager,
            # Placeholder for future implementations
            # "langfuse": LangfusePromptManager,
            # "langsmith": LangsmithPromptManager,
        }
        self._default_manager: Optional[str] = None
    
    def register_manager_type(self, name: str, manager_class: Type[BasePromptManager]):
        """Register a new manager type"""
        self._manager_types[name] = manager_class
    
    def create_manager(self, name: str, manager_type: str = "local", **kwargs) -> bool:
        """Create a new manager instance"""
        if manager_type not in self._manager_types:
            raise ValueError(f"Unknown manager type: {manager_type}")
        
        manager_class = self._manager_types[manager_type]
        manager_instance = manager_class(**kwargs)
        
        self._managers[name] = manager_instance
        
        # Set as default if it's the first one
        if self._default_manager is None:
            self._default_manager = name
        
        return True
    
    def get_manager(self, name: Optional[str] = None) -> Optional[BasePromptManager]:
        """Get a manager instance"""
        if name is None:
            name = self._default_manager
        
        if name is None:
            return None
        
        return self._managers.get(name)
    
    def set_default_manager(self, name: str) -> bool:
        """Set the default manager"""
        if name not in self._managers:
            return False
        
        self._default_manager = name
        return True
    
    def list_managers(self) -> Dict[str, str]:
        """List all registered managers with their types"""
        return {
            name: type(manager).__name__
            for name, manager in self._managers.items()
        }
    
    def remove_manager(self, name: str) -> bool:
        """Remove a manager instance"""
        if name not in self._managers:
            return False
        
        # If removing the default, set another as default
        if self._default_manager == name:
            remaining = [n for n in self._managers.keys() if n != name]
            self._default_manager = remaining[0] if remaining else None
        
        del self._managers[name]
        return True


# Global registry instance
_registry = PromptManagerRegistry()


def get_prompt_manager(name: Optional[str] = None) -> Optional[BasePromptManager]:
    """Get a prompt manager from the global registry"""
    return _registry.get_manager(name)


def create_prompt_manager(name: str, manager_type: str = "local", **kwargs) -> bool:
    """Create a new prompt manager in the global registry"""
    return _registry.create_manager(name, manager_type, **kwargs)


def set_default_prompt_manager(name: str) -> bool:
    """Set the default prompt manager in the global registry"""
    return _registry.set_default_manager(name)


def register_prompt_manager_type(name: str, manager_class: Type[BasePromptManager]):
    """Register a new prompt manager type in the global registry"""
    _registry.register_manager_type(name, manager_class)


# Convenience functions for common operations
def create_prompt(name: str, content: str, **kwargs) -> bool:
    """Create a prompt using the default manager"""
    manager = get_prompt_manager()
    if not manager:
        raise RuntimeError("No prompt manager available")
    
    from .base_prompt_manager import PromptTemplate
    prompt = PromptTemplate(name=name, content=content, **kwargs)
    return manager.create_prompt(prompt)


def get_prompt(name: str, manager_name: Optional[str] = None) -> Optional[str]:
    """Get a prompt content by name"""
    manager = get_prompt_manager(manager_name)
    if not manager:
        return None
    
    prompt = manager.get_prompt(name)
    return prompt.content if prompt else None


def format_prompt(name: str, **kwargs) -> str:
    """Format a prompt by name with variables"""
    manager = get_prompt_manager()
    if not manager:
        raise RuntimeError("No prompt manager available")
    
    return manager.format_prompt(name, **kwargs)


def list_prompts(category: Optional[str] = None, manager_name: Optional[str] = None) -> list:
    """List prompt names"""
    manager = get_prompt_manager(manager_name)
    if not manager:
        return []
    
    return manager.list_prompts(category=category)
