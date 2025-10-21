"""
Audit log for Workspace entity.

Tracks all changes to workspace configurations and membership.
"""

from typing import Optional
from uuid import UUID
from sqlalchemy import String, Integer, Index
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class WorkspaceAuditLog(BaseAuditLog):
    """
    Audit log specifically for Workspace entities.
    
    Tracks workspace modifications including membership changes and configuration updates.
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
        Index("ix_workspace_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_workspace_audit_account", "account_id", "performed_at"),
        Index("ix_workspace_audit_slug", "workspace_slug", "performed_at"),
        Index(
            "ix_workspace_audit_recent",
            "performed_at"
        ),
    )