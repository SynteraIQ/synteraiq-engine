"""
Flow Events Package

Provides a simple event broadcasting system for workflows.
Events can be defined anywhere in the codebase with decorator-based
registration and broadcast to all running workflows.
"""

from flow.events.base import (
    BaseEvent,
    EventMetadata,
    EventType,
    EventCategory,
    EventContext,
    EventEnvelope,
    EventNotFoundError,
    EventValidationError,
)
from flow.events.registry import (
    EventRegistry,
    register_event,
    event_registry,
    get_registry,
)
from flow.events.emitter import (
    broadcast_event,
    emit_event,
)

__all__ = [
    # Base classes
    "BaseEvent",
    "EventMetadata",
    "EventType",
    "EventCategory",
    "EventContext",
    "EventEnvelope",
    # Exceptions
    "EventNotFoundError",
    "EventValidationError",
    # Registry
    "EventRegistry",
    "register_event",
    "event_registry",
    "get_registry",
    # Emitter
    "broadcast_event",
    "emit_event",
]
