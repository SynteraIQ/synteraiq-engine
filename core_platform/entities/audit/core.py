"""
Audit logs for core platform entities: Account, User, and Workspace.

These are the most frequently accessed audit tables for platform operations.
"""

from typing import Optional, Dict, Any
from uuid import UUID

from sqlalchemy import String, Integer, Index, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class AccountAuditLog(BaseAuditLog):
    """
    Audit log specifically for Account entities.
    
    Optimized for account-specific queries and includes account-specific fields.
    """
    __tablename__ = "account_audit_logs"
    
    # Account-specific fields
    account_slug: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Account slug for faster lookups"
    )
    
    account_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Account name at time of audit"
    )
    
    subscription_tier: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Subscription tier at time of action"
    )
    
    __table_args__ = (
        # Composite indexes for common queries
        Index("ix_account_audit_entity_timestamp", "entity_id", "timestamp"),
        Index("ix_account_audit_user_timestamp", "user_id", "timestamp"),
        Index("ix_account_audit_slug_timestamp", "account_slug", "timestamp"),
        
        # Partial index for recent entries (last 30 days)
        Index(
            "ix_account_audit_recent",
            "timestamp",
            postgresql_where=text("timestamp > CURRENT_TIMESTAMP - INTERVAL '30 days'")
        ),
        
        # Index for compliance queries
        Index("ix_account_audit_action_entity", "action", "entity_id", "timestamp"),
    )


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
        Index("ix_user_audit_entity_timestamp", "entity_id", "timestamp"),
        Index("ix_user_audit_affected_user", "affected_user_id", "timestamp"),
        Index("ix_user_audit_email", "affected_email", "timestamp"),
        Index("ix_user_audit_security", "security_action", "timestamp",
              postgresql_where=text("security_action = true")),
        Index(
            "ix_user_audit_recent",
            "timestamp",
            postgresql_where=text("timestamp > CURRENT_TIMESTAMP - INTERVAL '30 days'")
        ),
    )


class WorkspaceAuditLog(BaseAuditLog):
    """
    Audit log specifically for Workspace entities.
    """
    __tablename__ = "workspace_audit_logs"
    
    # Workspace-specific fields
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="Account this workspace belongs to"
    )
    
    workspace_slug: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Workspace slug for faster lookups"
    )
    
    workspace_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Workspace name at time of audit"
    )
    
    member_count: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Number of members at time of action"
    )
    
    __table_args__ = (
        Index("ix_workspace_audit_entity_timestamp", "entity_id", "timestamp"),
        Index("ix_workspace_audit_account", "account_id", "timestamp"),
        Index("ix_workspace_audit_slug", "workspace_slug", "timestamp"),
        Index(
            "ix_workspace_audit_recent",
            "timestamp",
            postgresql_where=text("timestamp > CURRENT_TIMESTAMP - INTERVAL '30 days'")
        ),
    )