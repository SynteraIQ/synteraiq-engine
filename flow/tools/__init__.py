"""
Flow Tools Package

Provides a flexible tool registry system for custom workflow builders.
Tools can be defined anywhere in the codebase and are automatically
discovered at startup via decorator-based registration.
"""

from flow.tools.base import (
    BaseTool,
    ToolMetadata,
    ToolCategory,
    ToolExecutionError,
    ToolNotFoundError,
    ToolValidationError,
)
from flow.tools.registry import (
    ToolRegistry,
    register_tool,
    tool_registry,
    get_registry,
)

# Import builtin tools to register them
from flow.tools.builtin import notification_tools

__all__ = [
    # Base classes
    "BaseTool",
    "ToolMetadata",
    "ToolCategory",
    # Exceptions
    "ToolExecutionError",
    "ToolNotFoundError",
    "ToolValidationError",
    # Registry
    "ToolRegistry",
    "register_tool",
    "tool_registry",
    "get_registry",
]

