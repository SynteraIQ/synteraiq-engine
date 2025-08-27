"""
Base audit log class for all entity-specific audit tables.

Provides common fields and functionality for audit trail tracking.
"""

from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID

from sqlalchemy import String, DateTime, Index, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.base import BaseEntity


class BaseAuditLog(BaseEntity):
    """
    Abstract base class for entity-specific audit logs.
    
    Each entity type will have its own audit table inheriting from this.
    """
    __abstract__ = True
    
    # Common audit fields
    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Action performed (CREATE, UPDATE, DELETE, etc.)"
    )
    
    entity_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="ID of entity being audited"
    )
    
    performed_by: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,  # Can be null for system actions
        index=True,
        comment="User who performed the action"
    )
    
    performed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text('now()'),
        nullable=False,
        index=True,
        comment="When the action was performed"
    )
    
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
    
    reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for the change"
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
    
    session_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Session ID for tracking user sessions"
    )