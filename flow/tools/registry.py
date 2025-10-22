"""
Tool Registry - Central registration and discovery for workflow tools.

This module provides a centralized registry for all tools in the system,
enabling dynamic discovery, registration, and instantiation of tools across
distributed feature modules. Tools can be defined anywhere in the codebase
and are automatically discovered at startup.

Key Features:
- Decorator-based registration (@register_tool)
- Distributed tool discovery across multiple directories
- Thread-safe singleton pattern
- Schema introspection for frontend integration
- No explicit imports required - tools auto-register when modules load
"""
import os
import sys
import importlib
import inspect
import threading
import logging
from pathlib import Path
from typing import Dict, Type, Optional, List, Set, Any, TypeVar, overload, Callable
from dataclasses import dataclass

from flow.tools.base import BaseTool, ToolMetadata, ToolNotFoundError

logger = logging.getLogger(__name__)


# Global registry storage (module-level singleton)
_TOOL_REGISTRY: Dict[str, Type[BaseTool]] = {}
_TOOL_INSTANCES: Dict[str, BaseTool] = {}  # Cached tool instances
_REGISTRY_LOCK = threading.Lock()
_DISCOVERED_MODULES: Set[str] = set()

_T = TypeVar('_T', bound=BaseTool)

@overload
def register_tool(name: str) -> Callable[[Type[_T]], Type[_T]]: ...

@overload
def register_tool(name: None = None) -> Callable[[Type[_T]], Type[_T]]: ...

@overload
def register_tool(name: Type[_T]) -> Type[_T]: ...

def register_tool(name = None):
    """
    Decorator to register a tool class in the global registry.
    
    The decorator executes immediately when the class is defined, registering
    the tool to the global singleton registry. No explicit import is needed -
    the tool is automatically available once its module is loaded.
    
    Usage:
        @register_tool()
        class MyTool(BaseTool):
            name = "my_tool"
            ...
        
        # Or with explicit name:
        @register_tool("custom_name")
        class MyTool(BaseTool):
            ...
    
    Args:
        name: Optional tool name override. If not provided, uses tool.name attribute
    
    Returns:
        Decorator function that registers the tool class
    """
    def decorator(cls: Type[_T]) -> Type[_T]:
        # Validate that cls is a BaseTool subclass
        if not issubclass(cls, BaseTool):
            logger.error(f"Cannot register {cls.__name__}: must inherit from BaseTool")
            return cls
        
        # Determine tool name
        tool_name = name or getattr(cls, 'name', None) or cls.__name__
        
        # Register to global registry (thread-safe)
        with _REGISTRY_LOCK:
            if tool_name in _TOOL_REGISTRY:
                logger.warning(
                    f"Tool '{tool_name}' is already registered "
                    f"(existing: {_TOOL_REGISTRY[tool_name].__name__}, "
                    f"new: {cls.__name__}). Overwriting."
                )
            
            _TOOL_REGISTRY[tool_name] = cls
            logger.debug(f"Registered tool: '{tool_name}' -> {cls.__module__}.{cls.__name__}")
        
        return cls
    
    # Support both @register_tool and @register_tool()
    if name is not None and inspect.isclass(name):
        # Called as @register_tool (without parentheses)
        cls = name
        name = None
        return decorator(cls)
    
    return decorator


class ToolRegistry:
    """
    Singleton registry for managing workflow tools.
    
    The ToolRegistry provides centralized access to all registered tools,
    with support for:
    - Tool lookup by name
    - Tool instantiation with caching
    - Schema introspection
    - Distributed discovery across multiple directories
    - Thread-safe operations
    
    Usage:
        # Get the singleton instance
        registry = ToolRegistry.get_instance()
        
        # Discover tools from directories
        registry.discover_from_paths(["agents", "core_platform", "flow/tools/builtin"])
        
        # Get a tool
        tool = registry.get_tool("my_tool")
        result = await tool.run(inputs)
    """
    
    _instance: Optional['ToolRegistry'] = None
    _instance_lock = threading.Lock()
    
    def __init__(self):
        """Initialize registry (use get_instance() instead)."""
        self._skip_dirs = {
            '__pycache__', 
            '.git', 
            'venv', 
            'env',
            '.venv',
            'node_modules',
            'tests',
            'test',
            '.pytest_cache',
            'migrations',
            'alembic'
        }
        self._skip_files = {
            '__init__.py',
            'conftest.py',
            'setup.py'
        }
    
    @classmethod
    def get_instance(cls) -> 'ToolRegistry':
        """
        Get the singleton registry instance.
        
        Thread-safe singleton pattern ensures only one registry exists.
        
        Returns:
            The global ToolRegistry instance
        """
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
                    logger.debug("Created ToolRegistry singleton instance")
        return cls._instance
    
    def get_tool(self, name: str, force_new: bool = False) -> BaseTool:
        """
        Get a tool instance by name.
        
        Tools are cached by default for efficiency. Use force_new=True
        to get a fresh instance.
        
        Args:
            name: Tool name to lookup
            force_new: If True, create new instance instead of using cached
            
        Returns:
            Tool instance ready for execution
            
        Raises:
            ToolNotFoundError: If tool name is not registered
        """
        # Check if tool is registered
        if name not in _TOOL_REGISTRY:
            available = list(_TOOL_REGISTRY.keys())
            logger.error(f"Tool '{name}' not found. Available tools: {available}")
            raise ToolNotFoundError(name)
        
        # Return cached instance if available
        if not force_new and name in _TOOL_INSTANCES:
            return _TOOL_INSTANCES[name]
        
        # Create new instance
        tool_class = _TOOL_REGISTRY[name]
        try:
            tool_instance = tool_class()
            
            # Cache the instance
            if not force_new:
                with _REGISTRY_LOCK:
                    _TOOL_INSTANCES[name] = tool_instance
            
            logger.debug(f"Created instance of tool '{name}'")
            return tool_instance
            
        except Exception as e:
            logger.error(f"Failed to instantiate tool '{name}': {e}")
            raise
    
    def get_tool_class(self, name: str) -> Type[BaseTool]:
        """
        Get the tool class (not instance) by name.
        
        Args:
            name: Tool name to lookup
            
        Returns:
            Tool class
            
        Raises:
            ToolNotFoundError: If tool name is not registered
        """
        if name not in _TOOL_REGISTRY:
            raise ToolNotFoundError(name)
        return _TOOL_REGISTRY[name]
    
    def list_tools(self) -> List[str]:
        """
        List all registered tool names.
        
        Returns:
            List of tool names
        """
        return list(_TOOL_REGISTRY.keys())
    
    def get_all_metadata(self) -> Dict[str, ToolMetadata]:
        """
        Get metadata for all registered tools.
        
        Returns:
            Dictionary mapping tool names to their metadata
        """
        metadata = {}
        for name, tool_class in _TOOL_REGISTRY.items():
            try:
                metadata[name] = tool_class.get_metadata()
            except Exception as e:
                logger.warning(f"Failed to get metadata for tool '{name}': {e}")
        return metadata
    
    def get_tool_metadata(self, name: str) -> ToolMetadata:
        """
        Get metadata for a specific tool.
        
        Args:
            name: Tool name
            
        Returns:
            Tool metadata
            
        Raises:
            ToolNotFoundError: If tool name is not registered
        """
        tool_class = self.get_tool_class(name)
        return tool_class.get_metadata()
    
    def is_registered(self, name: str) -> bool:
        """
        Check if a tool is registered.
        
        Args:
            name: Tool name
            
        Returns:
            True if tool is registered
        """
        return name in _TOOL_REGISTRY
    
    def discover_from_paths(self, base_paths: List[str]) -> Dict[str, int]:
        """
        Discover and import tool modules from multiple base paths.
        
        This method recursively scans the specified directories and imports
        all Python modules. When modules are imported, any @register_tool
        decorators execute automatically, registering tools to the global
        registry.
        
        The discovery process is resilient - if a module fails to import,
        it logs a warning and continues with other modules.
        
        Args:
            base_paths: List of directory paths to scan for tools
            
        Returns:
            Dictionary with statistics:
                - "scanned_modules": Number of modules scanned
                - "imported_modules": Number successfully imported
                - "failed_modules": Number that failed to import
                - "registered_tools": Number of tools registered
        
        Example:
            registry.discover_from_paths([
                "flow/tools/builtin",
                "agents",
                "core_platform/services"
            ])
        """
        stats = {
            "scanned_modules": 0,
            "imported_modules": 0,
            "failed_modules": 0,
            "registered_tools": len(_TOOL_REGISTRY)
        }
        
        initial_tool_count = len(_TOOL_REGISTRY)
        
        logger.info(f"Starting tool discovery from {len(base_paths)} base paths")
        
        for base_path in base_paths:
            logger.debug(f"Discovering tools in: {base_path}")
            path_stats = self._discover_in_directory(base_path)
            
            # Aggregate statistics
            stats["scanned_modules"] += path_stats["scanned"]
            stats["imported_modules"] += path_stats["imported"]
            stats["failed_modules"] += path_stats["failed"]
        
        # Calculate newly registered tools
        final_tool_count = len(_TOOL_REGISTRY)
        stats["registered_tools"] = final_tool_count - initial_tool_count
        
        logger.info(
            f"Tool discovery complete: "
            f"scanned={stats['scanned_modules']}, "
            f"imported={stats['imported_modules']}, "
            f"failed={stats['failed_modules']}, "
            f"new_tools={stats['registered_tools']}"
        )
        
        return stats
    
    def _discover_in_directory(self, directory: str) -> Dict[str, int]:
        """
        Recursively discover and import modules in a directory.
        
        Args:
            directory: Directory path to scan
            
        Returns:
            Statistics dictionary with scanned/imported/failed counts
        """
        stats = {"scanned": 0, "imported": 0, "failed": 0}
        
        # Convert to absolute path
        if not os.path.isabs(directory):
            # Assume relative to project root (where synteraiq-engine is)
            project_root = self._get_project_root()
            directory = os.path.join(project_root, directory)
        
        # Check if directory exists
        if not os.path.isdir(directory):
            logger.warning(f"Directory not found: {directory}")
            return stats
        
        # Walk directory tree
        for root, dirs, files in os.walk(directory):
            # Filter out directories to skip
            dirs[:] = [d for d in dirs if d not in self._skip_dirs]
            
            # Process Python files
            for file in files:
                if not file.endswith('.py') or file in self._skip_files:
                    continue
                
                stats["scanned"] += 1
                
                # Convert file path to module name
                file_path = os.path.join(root, file)
                module_name = self._path_to_module(file_path)
                
                # Skip if already discovered
                if module_name in _DISCOVERED_MODULES:
                    continue
                
                # Try to import the module
                try:
                    importlib.import_module(module_name)
                    _DISCOVERED_MODULES.add(module_name)
                    stats["imported"] += 1
                    logger.debug(f"Imported: {module_name}")
                    
                except Exception as e:
                    stats["failed"] += 1
                    logger.debug(f"Failed to import {module_name}: {type(e).__name__}: {e}")
        
        return stats
    
    def _path_to_module(self, file_path: str) -> str:
        """
        Convert a file path to a Python module name.
        
        Examples:
            /path/to/synteraiq-engine/agents/common/tool.py -> agents.common.tool
            agents/proposal/tools.py -> agents.proposal.tools
        
        Args:
            file_path: Absolute or relative file path
            
        Returns:
            Module name suitable for importlib.import_module()
        """
        # Normalize path
        file_path = os.path.normpath(file_path)
        
        # Remove .py extension
        if file_path.endswith('.py'):
            file_path = file_path[:-3]
        
        # Find the project root (where synteraiq-engine is)
        project_root = self._get_project_root()
        
        # Make path relative to project root
        if file_path.startswith(project_root):
            relative_path = os.path.relpath(file_path, project_root)
        else:
            relative_path = file_path
        
        # Convert path separators to dots
        module_name = relative_path.replace(os.sep, '.')
        
        return module_name
    
    def _get_project_root(self) -> str:
        """
        Get the project root directory (where synteraiq-engine is).
        
        Returns:
            Absolute path to project root
        """
        # Start from the flow/tools directory (where this file is)
        current_file = os.path.abspath(__file__)
        
        # Go up: flow/tools/registry.py -> flow/tools -> flow -> synteraiq-engine
        flow_tools_dir = os.path.dirname(current_file)
        flow_dir = os.path.dirname(flow_tools_dir)
        project_root = os.path.dirname(flow_dir)
        
        return project_root
    
    def clear_cache(self):
        """Clear cached tool instances."""
        with _REGISTRY_LOCK:
            _TOOL_INSTANCES.clear()
        logger.debug("Cleared tool instance cache")
    
    def reset(self):
        """
        Reset the registry (for testing).
        
        WARNING: This clears all registered tools. Use only in tests.
        """
        with _REGISTRY_LOCK:
            _TOOL_REGISTRY.clear()
            _TOOL_INSTANCES.clear()
            _DISCOVERED_MODULES.clear()
        logger.warning("Registry has been reset (all tools cleared)")


# Convenience function to get the singleton instance
def get_registry() -> ToolRegistry:
    """
    Get the global tool registry instance.
    
    Returns:
        The singleton ToolRegistry instance
    """
    return ToolRegistry.get_instance()


# Export the singleton instance for convenience
tool_registry = ToolRegistry.get_instance()


__all__ = [
    "ToolRegistry",
    "register_tool",
    "tool_registry",
    "get_registry",
]

