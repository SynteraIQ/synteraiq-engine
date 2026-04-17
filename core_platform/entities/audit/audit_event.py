"""
AuditEvent entity - Universal event for event-sourcing audit system.

Increment 1: Entity definition only, no business logic dependencies.
Safe to deploy - just a data model.

NOTE: This does NOT inherit from BaseEntity because:
- Event store has its own schema (no created_by, updated_by, etc.)
- Events are immutable (append-only)
- Different from regular entities
"""

from datetime import datetime, timezone
from typing import Dict, Any, Optional
from uuid import UUID, uuid4

from sqlalchemy import Column, String, TIMESTAMP
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import declarative_base

# Create base for audit entities (separate from main BaseEntity)
Base = declarative_base()


class AuditEvent(Base):
    """
    Universal audit event - source of truth for all system changes.

    Event Sourcing Pattern:
    - Immutable: Events are never updated or deleted
    - Append-only: New events are always added
    - Source of truth: Current state is derived from events
    - Replay: Can rebuild any entity state from its events

    Example Events:
    - workspace.created
    - workspace.updated
    - workspace.deleted
    - workspace.restored
    - proposal.created
    - proposal.status_changed
    - user.role_assigned
    """

    __tablename__ = "audit_events"

    # Primary key
    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)

    # Event identification
    event_type = Column(String(100), nullable=False)  # e.g., "workspace.created"
    entity_type = Column(String(50), nullable=False)  # e.g., "workspace"
    entity_id = Column(PG_UUID(as_uuid=True), nullable=False)  # ID of affected entity

    # Context
    account_id = Column(PG_UUID(as_uuid=True), nullable=False)  # Multi-tenancy
    actor_id = Column(PG_UUID(as_uuid=True), nullable=True)  # Who performed action

    # Link to entity-specific audit tables
    entity_audit_id = Column(
        PG_UUID(as_uuid=True),
        nullable=True,
        comment="FK to entity-specific audit table (workspace_audit_logs, etc.)"
    )

    # Event data
    payload = Column(JSONB, nullable=False)  # Full event data
    event_metadata = Column("metadata", JSONB, nullable=True)  # Request context

    # Temporal
    timestamp = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    # Streaming
    stream_id = Column(String(100), nullable=False)  # logical grouping id for the event

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"<AuditEvent(id={self.id}, "
            f"event_type='{self.event_type}', "
            f"entity_type='{self.entity_type}', "
            f"entity_id={self.entity_id}, "
            f"timestamp={self.timestamp})>"
        )

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert event to dictionary for API responses or streaming.

        Returns:
            Dict with all event data
        """
        return {
            "id": str(self.id),
            "event_type": self.event_type,
            "entity_type": self.entity_type,
            "entity_id": str(self.entity_id),
            "account_id": str(self.account_id),
            "actor_id": str(self.actor_id) if self.actor_id else None,
            "entity_audit_id": str(self.entity_audit_id) if self.entity_audit_id else None,
            "payload": self.payload,
            "metadata": self.event_metadata,
            "timestamp": self.timestamp.isoformat(),
            "stream_id": self.stream_id
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AuditEvent":
        """
        Create event from dictionary.

        Args:
            data: Event data dictionary

        Returns:
            AuditEvent instance
        """
        entity_audit_id = data.get("entity_audit_id")
        if entity_audit_id and isinstance(entity_audit_id, str):
            entity_audit_id = UUID(entity_audit_id)

        return cls(
            event_type=data["event_type"],
            entity_type=data["entity_type"],
            entity_id=UUID(data["entity_id"]) if isinstance(data["entity_id"], str) else data["entity_id"],
            account_id=UUID(data["account_id"]) if isinstance(data["account_id"], str) else data["account_id"],
            actor_id=UUID(data["actor_id"]) if data.get("actor_id") and isinstance(data["actor_id"], str) else data.get("actor_id"),
            entity_audit_id=entity_audit_id,
            payload=data["payload"],
            event_metadata=data.get("metadata"),
            stream_id=data["stream_id"]
        )
