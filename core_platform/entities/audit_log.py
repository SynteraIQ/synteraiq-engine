"""
Audit log entity for tracking all changes.

Provides immutable audit trail for compliance and debugging.
"""

from __future__ import annotations
from typing import Optional, Dict, Any
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import Column, String, DateTime, JSON, Index, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.base import BaseEntity


class AuditLog(BaseEntity):
    """
    Immutable audit log entries.
    
    Features:
    - Tracks all entity changes
    - Stores before/after values
    - Cannot be modified or deleted
    - Indexed for efficient queries
    """
    
    __tablename__ = "audit_logs"
    
    # Entity being audited
    entity_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
        comment="Type/class of entity being audited"
    )
    
    entity_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="ID of entity being audited"
    )
    
    # Action performed
    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Action performed (CREATE, UPDATE, DELETE, etc.)"
    )
    
    # Who performed it
    user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="User who performed the action"
    )
    
    # When it happened
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
        comment="When the action occurred"
    )
    
    # What changed
    old_values: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="State before change (for UPDATE/DELETE)"
    )
    
    new_values: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="State after change (for CREATE/UPDATE)"
    )
    
    # Why it changed
    reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for the change"
    )
    
    # Additional context
    audit_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Additional metadata (IP, user agent, etc.)",
        name="metadata"  # Use 'metadata' as the database column name
    )
    
    # Request tracking
    request_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Request ID for correlation"
    )
    
    # Session info
    session_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Session ID for tracking user sessions"
    )
    
    __table_args__ = (
        # Composite index for common queries
        Index("ix_audit_entity_timestamp", "entity_type", "entity_id", "timestamp"),
        Index("ix_audit_user_timestamp", "user_id", "timestamp"),
        Index("ix_audit_action_timestamp", "action", "timestamp"),
        
        # Index for date range queries
        Index(
            "ix_audit_recent",
            "timestamp",
            postgresql_where=text("timestamp > NOW() - INTERVAL '30 days'")
        ),
    )
    
    def __repr__(self) -> str:
        return (
            f"<AuditLog {self.action} on {self.entity_type}:"
            f"{self.entity_id} by {self.user_id} at {self.timestamp}>"
        )
    
    @property
    def is_create(self) -> bool:
        """Check if this is a CREATE action."""
        return self.action == "CREATE"
    
    @property
    def is_update(self) -> bool:
        """Check if this is an UPDATE action."""
        return self.action == "UPDATE"
    
    @property
    def is_delete(self) -> bool:
        """Check if this is a DELETE action."""
        return self.action in ["DELETE", "SOFT_DELETE"]
    
    @property
    def changed_fields(self) -> Dict[str, tuple[Any, Any]]:
        """
        Get fields that changed in an UPDATE.
        
        Returns:
            Dict mapping field name to (old_value, new_value)
        """
        if not self.is_update or not self.old_values or not self.new_values:
            return {}
        
        changes = {}
        all_keys = set(self.old_values.keys()) | set(self.new_values.keys())
        
        for key in all_keys:
            old_val = self.old_values.get(key)
            new_val = self.new_values.get(key)
            if old_val != new_val:
                changes[key] = (old_val, new_val)
        
        return changes