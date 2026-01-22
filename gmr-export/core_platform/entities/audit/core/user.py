"""
Audit log for User entity.

Tracks all changes to user profiles, permissions, and security-related actions.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from sqlalchemy import String, Index
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class UserAuditLog(BaseAuditLog):
    """
    Audit log specifically for User entities.
    
    Tracks user modifications with security-focused fields.
    """
    __tablename__ = "user_audit_logs"
    
    # User-specific fields
    affected_user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="The user being modified (entity_id)"
    )
    
    affected_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        index=True,
        comment="Email of affected user"
    )
    
    security_action: Mapped[Optional[bool]] = mapped_column(
        nullable=True,
        comment="Whether this was a security-related action"
    )
    
    permission_changes: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Permission changes if any"
    )
    
    __table_args__ = (
        Index("ix_user_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_user_audit_affected_user", "affected_user_id", "performed_at"),
        Index("ix_user_audit_email", "affected_email", "performed_at"),
        Index("ix_user_audit_security", "security_action", "performed_at"),
        Index(
            "ix_user_audit_recent",
            "performed_at"
        ),
    )