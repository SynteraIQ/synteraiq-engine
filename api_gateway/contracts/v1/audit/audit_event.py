"""
Audit Event Response Contracts

Defines response models for audit events with display-friendly fields.
"""

from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field


class AuditEventResponse(BaseModel):
    """Response model for a single audit event with display fields."""

    # Core fields
    id: UUID = Field(..., description="Audit event ID")
    event_type: str = Field(..., description="Type of event (e.g., 'department.created')")
    action_display: Optional[str] = Field(None, description="Display-friendly action (e.g., 'Created')")
    entity_type: str = Field(..., description="Type of entity (e.g., 'department')")
    entity_id: UUID = Field(..., description="ID of the affected entity")
    account_id: UUID = Field(..., description="Account ID")

    # Actor information
    actor_id: Optional[UUID] = Field(None, description="User who performed the action")
    actor_display: Optional[str] = Field(None, description="Display name of the actor")

    # Event data
    payload: Dict[str, Any] = Field(default_factory=dict, description="Event payload data")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")

    # Timestamps
    timestamp: datetime = Field(..., description="When the event occurred")
    timestamp_display: Optional[str] = Field(None, description="Formatted timestamp")
    timestamp_relative: Optional[str] = Field(None, description="Relative time (e.g., '2 hours ago')")

    # Stream information
    stream_id: str = Field(..., description="Event stream ID")
    entity_audit_id: Optional[UUID] = Field(None, description="Linked entity-specific audit log ID")

    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "event_type": "department.created",
                "entity_type": "department",
                "entity_id": "223e4567-e89b-12d3-a456-426614174000",
                "account_id": "323e4567-e89b-12d3-a456-426614174000",
                "actor_id": "423e4567-e89b-12d3-a456-426614174000",
                "actor_display": "John Doe",
                "payload": {
                    "code": "DEPT-001",
                    "name": "Engineering",
                    "parent_id": None
                },
                "metadata": None,
                "timestamp": "2024-01-15T10:30:00Z",
                "timestamp_display": "15/01/2024 at 10:30",
                "timestamp_relative": "2 hours ago",
                "stream_id": "account-323e4567-e89b-12d3-a456-426614174000",
                "entity_audit_id": None
            }
        }


class AuditEventListItemResponse(BaseModel):
    """Lightweight response model for audit event list items."""

    id: UUID
    event_type: str
    action_display: Optional[str] = None
    entity_type: str
    entity_id: UUID
    actor_display: Optional[str] = None
    timestamp_relative: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        from_attributes = True
