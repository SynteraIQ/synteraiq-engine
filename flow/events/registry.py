"""
Event Registry - Central registration and discovery for workflow events.

This module provides a centralized registry for all events in the system,
enabling dynamic discovery, registration, and schema validation. Events can
be defined anywhere in the codebase and are automatically discovered at startup.

Key Features:
- Decorator-based registration (@register_event)
- Distributed event discovery across multiple directories
- Thread-safe singleton pattern
- Schema introspection for validation
- No explicit imports required - events auto-register when modules load
"""
import os
import importlib
import inspect
import threading
import logging
from typing import Dict, Type, Optional, List, Set

from flow.events.base import BaseEvent, EventMetadata, EventNotFoundError

logger = logging.getLogger(__name__)


# Global registry storage (module-level singleton)
_EVENT_REGISTRY: Dict[str, Type[BaseEvent]] = {}
_REGISTRY_LOCK = threading.Lock()
_DISCOVERED_MODULES: Set[str] = set()


def register_event(name: Optional[str] = None):
    """
    Decorator to register an event class in the global registry.
    
    The decorator executes immediately when the class is defined, registering
    the event to the global singleton registry. No explicit import is needed -
    the event is automatically available once its module is loaded.
    
    Usage:
        @register_event()
        class PaymentReceivedEvent(BaseEvent):
            event_name = "payment_received"
            description = "Triggered when payment is received"
            
            class Payload(BaseModel):
                payment_id: str
                amount: float
        
        # Or with explicit name:
        @register_event("payment_received")
        class PaymentReceivedEvent(BaseEvent):
            ...
    
    Args:
        name: Optional event name override. If not provided, uses event.event_name
    
    Returns:
        Decorator function that registers the event class
    """
    def decorator(cls: Type[BaseEvent]) -> Type[BaseEvent]:
        # Validate that cls is a BaseEvent subclass
        if not issubclass(cls, BaseEvent):
            logger.error(f"Cannot register {cls.__name__}: must inherit from BaseEvent")
            return cls
        
        # Determine event name
        event_name = name or getattr(cls, 'event_name', None) or cls.__name__
        
        # Register to global registry (thread-safe)
        with _REGISTRY_LOCK:
            if event_name in _EVENT_REGISTRY:
                logger.warning(
                    f"Event '{event_name}' is already registered "
                    f"(existing: {_EVENT_REGISTRY[event_name].__name__}, "
                    f"new: {cls.__name__}). Overwriting."
                )
            
            _EVENT_REGISTRY[event_name] = cls
            logger.debug(f"Registered event: '{event_name}' -> {cls.__module__}.{cls.__name__}")
        
        return cls
    
    # Support both @register_event and @register_event()
    if name is not None and inspect.isclass(name):
        cls = name
        name = None
        return decorator(cls)
    
    return decorator


class EventRegistry:
    """
    Singleton registry for managing workflow events.
    
    The EventRegistry provides centralized access to all registered events,
    with support for:
    - Event lookup by name
    - Schema introspection
    - Distributed discovery across multiple directories
    - Thread-safe operations
    
    Usage:
        # Get the singleton instance
        registry = EventRegistry.get_instance()
        
        # Discover events from directories
        registry.discover_from_paths(["agents", "api_gateway", "flow/events"])
        
        # Get event metadata
        metadata = registry.get_event_metadata("payment_received")
        
        # Validate payload
        error = registry.validate_event_payload("payment_received", payload)
    """
    
    _instance: Optional['EventRegistry'] = None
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
    def get_instance(cls) -> 'EventRegistry':
        """
        Get the singleton registry instance.
        
        Thread-safe singleton pattern ensures only one registry exists.
        
        Returns:
            The global EventRegistry instance
        """
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
                    logger.debug("Created EventRegistry singleton instance")
        return cls._instance
    
    def get_event_class(self, name: str) -> Type[BaseEvent]:
        """
        Get the event class by name.
        
        Args:
            name: Event name to lookup
            
        Returns:
            Event class
            
        Raises:
            EventNotFoundError: If event name is not registered
        """
        if name not in _EVENT_REGISTRY:
            raise EventNotFoundError(name)
        return _EVENT_REGISTRY[name]
    
    def list_events(self) -> List[str]:
        """
        List all registered event names.
        
        Returns:
            List of event names
        """
        return list(_EVENT_REGISTRY.keys())
    
    def get_all_metadata(self) -> Dict[str, EventMetadata]:
        """
        Get metadata for all registered events.
        
        Returns:
            Dictionary mapping event names to their metadata
        """
        metadata = {}
        for name, event_class in _EVENT_REGISTRY.items():
            try:
                metadata[name] = event_class.get_metadata()
            except Exception as e:
                logger.warning(f"Failed to get metadata for event '{name}': {e}")
        return metadata
    
    def get_event_metadata(self, name: str) -> EventMetadata:
        """
        Get metadata for a specific event.
        
        Args:
            name: Event name
            
        Returns:
            Event metadata
            
        Raises:
            EventNotFoundError: If event name is not registered
        """
        event_class = self.get_event_class(name)
        return event_class.get_metadata()
    
    def validate_event_payload(self, name: str, payload: Dict) -> Optional[str]:
        """
        Validate payload against event schema.
        
        Args:
            name: Event name
            payload: Payload to validate
            
        Returns:
            Error message if validation fails, None if valid
        """
        try:
            event_class = self.get_event_class(name)
            return event_class.validate_payload(payload)
        except EventNotFoundError:
            return f"Event '{name}' not found"
        except Exception as e:
            return f"Validation error: {str(e)}"
    
    def is_registered(self, name: str) -> bool:
        """
        Check if an event is registered.
        
        Args:
            name: Event name
            
        Returns:
            True if event is registered
        """
        return name in _EVENT_REGISTRY
    
    def discover_from_paths(self, base_paths: List[str]) -> Dict[str, int]:
        """
        Discover and import event modules from multiple base paths.
        
        This method recursively scans the specified directories and imports
        all Python modules. When modules are imported, any @register_event
        decorators execute automatically, registering events to the global registry.
        
        Args:
            base_paths: List of directory paths to scan for events
            
        Returns:
            Dictionary with statistics
        
        Example:
            registry.discover_from_paths([
                "flow/events",
                "agents",
                "api_gateway/webhooks"
            ])
        """
        stats = {
            "scanned_modules": 0,
            "imported_modules": 0,
            "failed_modules": 0,
            "registered_events": len(_EVENT_REGISTRY)
        }
        
        initial_event_count = len(_EVENT_REGISTRY)
        
        logger.info(f"Starting event discovery from {len(base_paths)} base paths")
        
        for base_path in base_paths:
            logger.debug(f"Discovering events in: {base_path}")
            path_stats = self._discover_in_directory(base_path)
            
            stats["scanned_modules"] += path_stats["scanned"]
            stats["imported_modules"] += path_stats["imported"]
            stats["failed_modules"] += path_stats["failed"]
        
        final_event_count = len(_EVENT_REGISTRY)
        stats["registered_events"] = final_event_count - initial_event_count
        
        logger.info(
            f"Event discovery complete: "
            f"scanned={stats['scanned_modules']}, "
            f"imported={stats['imported_modules']}, "
            f"failed={stats['failed_modules']}, "
            f"new_events={stats['registered_events']}"
        )
        
        return stats
    
    def _discover_in_directory(self, directory: str) -> Dict[str, int]:
        """Recursively discover and import modules in a directory."""
        stats = {"scanned": 0, "imported": 0, "failed": 0}
        
        # Convert to absolute path
        if not os.path.isabs(directory):
            project_root = self._get_project_root()
            directory = os.path.join(project_root, directory)
        
        if not os.path.isdir(directory):
            logger.warning(f"Directory not found: {directory}")
            return stats
        
        for root, dirs, files in os.walk(directory):
            dirs[:] = [d for d in dirs if d not in self._skip_dirs]
            
            for file in files:
                if not file.endswith('.py') or file in self._skip_files:
                    continue
                
                stats["scanned"] += 1
                
                file_path = os.path.join(root, file)
                module_name = self._path_to_module(file_path)
                
                if module_name in _DISCOVERED_MODULES:
                    continue
                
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
        """Convert a file path to a Python module name."""
        file_path = os.path.normpath(file_path)
        
        if file_path.endswith('.py'):
            file_path = file_path[:-3]
        
        project_root = self._get_project_root()
        
        if file_path.startswith(project_root):
            relative_path = os.path.relpath(file_path, project_root)
        else:
            relative_path = file_path
        
        module_name = relative_path.replace(os.sep, '.')
        return module_name
    
    def _get_project_root(self) -> str:
        """Get the project root directory."""
        current_file = os.path.abspath(__file__)
        flow_events_dir = os.path.dirname(current_file)
        flow_dir = os.path.dirname(flow_events_dir)
        project_root = os.path.dirname(flow_dir)
        return project_root
    
    def reset(self):
        """
        Reset the registry (for testing).
        
        WARNING: This clears all registered events. Use only in tests.
        """
        with _REGISTRY_LOCK:
            _EVENT_REGISTRY.clear()
            _DISCOVERED_MODULES.clear()
        logger.warning("Event registry has been reset (all events cleared)")


# Convenience function to get the singleton instance
def get_registry() -> EventRegistry:
    """Get the global event registry instance."""
    return EventRegistry.get_instance()


# Export the singleton instance for convenience
event_registry = EventRegistry.get_instance()


__all__ = [
    "EventRegistry",
    "register_event",
    "event_registry",
    "get_registry",
]
