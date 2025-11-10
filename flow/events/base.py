"""
Base classes for workflow events.

This module defines event schemas, envelopes, and metadata for broadcasting events
to running workflows.
"""
from typing import Dict, Any, Type, Optional, Set, Iterable, Union
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timezone
import logging

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class EventType(Enum):
    """Standard event types."""
    WEBHOOK = "webhook"
    SIGNAL = "signal"
    TIMER = "timer"
    EXTERNAL = "external"
    INTERNAL = "internal"
    CUSTOM = "custom"


class EventCategory(str, Enum):
    """High-level categorization for events."""

    WORKFLOW = "workflow"
    APPROVAL = "approval"
    NOTIFICATION = "notification"
    AUDIT = "audit"
    SYSTEM = "system"
    FINANCE = "finance"
    CUSTOM = "custom"


@dataclass
class EventMetadata:
    """
    Metadata about an event.
    
    Provides information for event discovery, documentation, and schema validation.
    """
    name: str
    description: str
    event_type: EventType = EventType.CUSTOM
    version: str = "1.0.0"
    author: str = ""
    tags: Set[str] = field(default_factory=set)
    category: EventCategory = EventCategory.CUSTOM
    tenant_scoped: bool = True
    requires_correlation_id: bool = True
    requires_trace_id: bool = False
    required_context_keys: Set[str] = field(default_factory=set)
    optional_context_keys: Set[str] = field(default_factory=set)
    # Schema information
    payload_schema: Optional[Dict[str, Any]] = None
    # Broadcast settings
    signal_name: Optional[str] = None  # Signal name to send to workflows
    target_workflow_type: Optional[str] = None  # Target specific workflow type


class EventContext(BaseModel):
    """
    Context metadata transported with each event.

    Encapsulates tenant, tracing, and actor information for observability.
    """

    tenant_id: Optional[str] = Field(default=None, description="Tenant/account identifier")
    correlation_id: Optional[str] = Field(default=None, description="Correlation scope for chained events")
    causation_id: Optional[str] = Field(default=None, description="Originating event identifier")
    triggered_by: Optional[str] = Field(default=None, description="Actor or system that emitted the event")
    trace_id: Optional[str] = Field(default=None, description="Tracing identifier propagated to handlers")
    emitted_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the event was emitted",
    )


class EventEnvelope(BaseModel):
    """
    Canonical structure emitted to the ingestion layer.
    """

    event_name: str
    version: str
    payload: Dict[str, Any]
    context: EventContext


class BaseEvent:
    """
    Base class for workflow events.
    
    Events are registered with metadata and schema, then can be broadcast
    to all running workflows. No handler logic - just metadata and validation.
    
    Example:
        @register_event("payment_received")
        class PaymentReceivedEvent(BaseEvent):
            event_name = "payment_received"
            description = "Triggered when payment is received"
            
            class Payload(BaseModel):
                payment_id: str
                amount: float
                user_id: str
    """
    
    # Event identification (must be unique)
    event_name: str = ""
    description: str = ""
    event_type: EventType = EventType.CUSTOM
    category: EventCategory = EventCategory.CUSTOM
    signal_name: Optional[str] = None  # Signal name to send (defaults to event_name)
    version: str = "1.0.0"
    author: str = ""
    tenant_scoped: bool = True
    requires_correlation_id: bool = True
    requires_trace_id: bool = False
    required_context_keys: Set[str] = set()
    optional_context_keys: Set[str] = set()
    
    # Schema class (define as nested class)
    Payload: Type[BaseModel] = BaseModel
    
    @classmethod
    def get_metadata(cls) -> EventMetadata:
        """
        Get event metadata for introspection.
        
        Returns:
            EventMetadata with event information and schema
        """
        # Get schema as JSON Schema
        payload_schema = None
        
        if cls.Payload != BaseModel:
            payload_schema = cls.Payload.model_json_schema() if hasattr(cls.Payload, 'model_json_schema') else cls.Payload.schema()
        
        return EventMetadata(
            name=cls.event_name or cls.__name__,
            description=cls.description or cls.__doc__ or "",
            event_type=cls.event_type,
            payload_schema=payload_schema,
            version=cls.version,
            author=cls.author,
            category=cls.category,
            signal_name=cls.signal_name or cls.event_name,
            tenant_scoped=cls.tenant_scoped,
            requires_correlation_id=cls.requires_correlation_id,
            requires_trace_id=cls.requires_trace_id,
            required_context_keys=cls._get_required_context_keys(),
            optional_context_keys=set(cls.optional_context_keys),
            tags=set(cls._get_tags())
        )
    
    @classmethod
    def get_payload_schema(cls) -> Dict[str, Any]:
        """Get JSON schema for event payload."""
        if cls.Payload == BaseModel:
            return {}
        return cls.Payload.model_json_schema() if hasattr(cls.Payload, 'model_json_schema') else cls.Payload.schema()
    
    @classmethod
    def validate_payload(cls, payload: Dict[str, Any]) -> Optional[str]:
        """
        Validate payload against schema.
        
        Args:
            payload: Raw payload dictionary
            
        Returns:
            Error message if validation fails, None if valid
        """
        try:
            cls.Payload(**payload)
            return None
        except Exception as e:
            return f"Payload validation failed: {str(e)}"

    @classmethod
    def _get_tags(cls) -> Iterable[str]:
        """
        Get tags associated with the event.

        Subclasses can override `tags` attribute to provide additional metadata.
        """
        tags_attr = getattr(cls, "tags", set())
        if isinstance(tags_attr, (set, list, tuple)):
            return tags_attr
        if tags_attr is None:
            return []
        return [str(tags_attr)]

    @classmethod
    def _get_required_context_keys(cls) -> Set[str]:
        """
        Compute the required context keys for this event.

        Returns:
            Set of required context keys derived from class configuration.
        """
        required_keys: Set[str] = set(cls.required_context_keys)
        if cls.tenant_scoped:
            required_keys.add("tenant_id")
        if cls.requires_correlation_id:
            required_keys.add("correlation_id")
        if cls.requires_trace_id:
            required_keys.add("trace_id")
        return required_keys

    @classmethod
    def validate_context(
        cls, context: Optional[Union[EventContext, Dict[str, Any]]]
    ) -> Optional[str]:
        """
        Validate provided context dictionary against expected keys.

        Args:
            context: Context data supplied alongside the event (dict or EventContext).

        Returns:
            Error message if validation fails, None if valid.
        """
        if isinstance(context, EventContext):
            context_data: Dict[str, Any] = context.model_dump()
        else:
            context_data = context or {}
        missing_keys = [
            key for key in cls._get_required_context_keys() if not context_data.get(key)
        ]
        if missing_keys:
            return (
                "Context validation failed: missing required fields "
                f"{', '.join(sorted(missing_keys))}"
            )
        return None

    @classmethod
    def build_envelope(
        cls,
        payload: Dict[str, Any],
        context: Optional[Union[EventContext, Dict[str, Any]]] = None,
    ) -> EventEnvelope:
        """
        Construct an EventEnvelope containing validated payload and context.

        Raises:
            EventValidationError: If payload validation fails.
            ValueError: If required context fields are missing.
        """
        payload_error = cls.validate_payload(payload)
        if payload_error:
            raise EventValidationError(cls.event_name or cls.__name__, payload_error)

        context_model = (
            context
            if isinstance(context, EventContext)
            else EventContext(**(context or {}))
        )

        context_error = cls.validate_context(context_model)
        if context_error:
            raise ValueError(context_error)

        return EventEnvelope(
            event_name=cls.event_name or cls.__name__,
            version=cls.version,
            payload=payload,
            context=context_model,
        )


class EventNotFoundError(Exception):
    """Exception raised when an event is not found."""
    
    def __init__(self, event_name: str):
        self.event_name = event_name
        super().__init__(f"Event '{event_name}' not found in registry")


class EventValidationError(Exception):
    """Exception raised when event payload validation fails."""
    
    def __init__(self, event_name: str, errors: str):
        self.event_name = event_name
        self.errors = errors
        super().__init__(f"Event '{event_name}' validation failed: {errors}")


__all__ = [
    "BaseEvent",
    "EventMetadata",
    "EventType",
    "EventCategory",
    "EventContext",
    "EventEnvelope",
    "EventNotFoundError",
    "EventValidationError",
]

