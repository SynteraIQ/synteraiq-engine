"""
Base classes for workflow events.

This module defines event schemas and metadata for broadcasting events
to running workflows.
"""
from typing import Dict, Any, Type, Optional, Set
from dataclasses import dataclass, field
from enum import Enum
from pydantic import BaseModel
import logging

logger = logging.getLogger(__name__)


class EventType(Enum):
    """Standard event types."""
    WEBHOOK = "webhook"
    SIGNAL = "signal"
    TIMER = "timer"
    EXTERNAL = "external"
    INTERNAL = "internal"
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
    # Schema information
    payload_schema: Optional[Dict[str, Any]] = None
    # Broadcast settings
    signal_name: Optional[str] = None  # Signal name to send to workflows
    target_workflow_type: Optional[str] = None  # Target specific workflow type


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
    signal_name: Optional[str] = None  # Signal name to send (defaults to event_name)
    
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
            signal_name=cls.signal_name or cls.event_name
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
    "EventNotFoundError",
    "EventValidationError",
]

