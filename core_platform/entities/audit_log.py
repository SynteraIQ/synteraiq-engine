"""
Generic audit log entity for backward compatibility.

This provides a single-table audit log approach for simple use cases.
For high-performance production use, consider using entity-specific audit tables
from the audit/ module instead.
"""

from typing import Optional, Dict, Any
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import String, DateTime, Index, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.base import BaseEntity


class AuditLog(BaseEntity):
    """
    Generic audit log table for all entities.
    
    Note: For production deployments with high audit volume, use entity-specific
    audit tables from core_platform.entities.audit instead.
    """
    __tablename__ = "audit_logs"
    
    # Entity information
    entity_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
        comment="Type of entity being audited"
    )
    
    entity_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="ID of entity being audited"
    )
    
    # Action details
    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Action performed (CREATE, UPDATE, DELETE, etc.)"
    )
    
    user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="User who performed the action"
    )
    
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
        comment="When the action occurred"
    )
    
    # Change tracking
    old_values: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="State before change (for UPDATE/DELETE)"
    )
    
    new_values: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="State after change (for CREATE/UPDATE)"
    )
    
    changed_fields: Mapped[Optional[list]] = mapped_column(
        JSONB,
        nullable=True,
        comment="List of fields that changed"
    )
    
    # Additional context
    reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for the change"
    )
    
    audit_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Additional audit metadata"
    )
    
    ip_address: Mapped[Optional[str]] = mapped_column(
        String(45),  # Supports IPv6
        nullable=True,
        index=True,
        comment="IP address of the request"
    )
    
    user_agent: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="User agent of the request"
    )
    
    request_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Request ID for correlation"
    )
    
    __table_args__ = (
        # Composite indexes for common queries
        Index("ix_audit_logs_entity", "entity_type", "entity_id", "timestamp"),
        Index("ix_audit_logs_user", "user_id", "timestamp"),
        Index("ix_audit_logs_action", "action", "timestamp"),
        
        # Partial index for recent entries (last 30 days)
        Index(
            "ix_audit_logs_recent",
            "timestamp",
            postgresql_where=text("timestamp > CURRENT_TIMESTAMP - INTERVAL '30 days'")
        ),
    )