"""
Handler registry for the workflow event dispatcher.

Provides decorator-based registration of async handlers with metadata such
as concurrency limits, priorities, and optional timeouts.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, List, Optional

from core_platform.entities.workflow.workflow_event import WorkflowEvent
from flow.events.base import EventEnvelope


HandlerCallable = Callable[[WorkflowEvent, EventEnvelope], Awaitable[None]]


@dataclass
class HandlerDefinition:
    """Metadata describing a registered event handler."""

    event_name: str
    func: HandlerCallable
    priority: int = 100
    max_concurrency: int = 1
    timeout_seconds: Optional[float] = None
    name: str = field(default="", init=False)

    def __post_init__(self) -> None:
        self.name = self.func.__name__


class HandlerRegistry:
    """In-memory registry of event handlers."""

    def __init__(self) -> None:
        self._handlers: Dict[str, List[HandlerDefinition]] = {}

    def register(self, definition: HandlerDefinition) -> None:
        handlers = self._handlers.setdefault(definition.event_name, [])
        handlers.append(definition)
        handlers.sort(key=lambda d: d.priority)

    def get(self, event_name: str) -> List[HandlerDefinition]:
        return list(self._handlers.get(event_name, []))

    def all(self) -> Dict[str, List[HandlerDefinition]]:
        return {name: list(defs) for name, defs in self._handlers.items()}

    def reset(self) -> None:
        self._handlers.clear()


handler_registry = HandlerRegistry()


def event_handler(
    event_name: str,
    *,
    priority: int = 100,
    max_concurrency: int = 1,
    timeout_seconds: Optional[float] = None,
) -> Callable[[HandlerCallable], HandlerCallable]:
    """
    Decorator to register an async handler for a workflow event.

    Args:
        event_name: Name of the registered event.
        priority: Lower numbers execute first when multiple handlers exist.
        max_concurrency: Maximum concurrent invocations per handler.
        timeout_seconds: Optional timeout applied to handler execution.
    """

    def decorator(func: HandlerCallable) -> HandlerCallable:
        if not asyncio.iscoroutinefunction(func):
            raise TypeError("Event handler must be an async function.")

        definition = HandlerDefinition(
            event_name=event_name,
            func=func,
            priority=priority,
            max_concurrency=max(1, max_concurrency),
            timeout_seconds=timeout_seconds,
        )
        handler_registry.register(definition)
        return func

    return decorator


__all__ = [
    "HandlerDefinition",
    "handler_registry",
    "event_handler",
]

