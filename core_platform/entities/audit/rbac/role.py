"""
Audit logs for RBAC (Role-Based Access Control) entities.

Critical for security compliance and access control auditing.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import String, DateTime, Index, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class RoleAuditLog(BaseAuditLog):
    """
    Audit log for RBAC changes (roles, permissions, assignments).

    Critical for security compliance and access control auditing.

    Note: role_audit_logs table has legacy NOT NULL columns changed_by, changed_at
    (from original migration). They are mapped here so INSERTs satisfy the constraint.
    """
    __tablename__ = "role_audit_logs"

    # Legacy columns (table has NOT NULL; set when writing so insert succeeds)
    changed_by: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,  # DB may be NOT NULL; app sets from performed_by when writing
        index=True,
        comment="Legacy: user who performed (maps to performed_by for new rows)",
    )
    changed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=text("now()"),
        comment="Legacy: when performed (maps to performed_at for new rows)",
    )

    # RBAC-specific fields
    role_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="Role being modified"
    )
    
    role_name: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="Role name for easier querying"
    )
    
    affected_user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="User affected by role change"
    )
    
    permission_grant: Mapped[Optional[bool]] = mapped_column(
        nullable=True,
        comment="True if granting, False if revoking"
    )
    
    permissions_affected: Mapped[Optional[list]] = mapped_column(
        JSONB,
        nullable=True,
        comment="List of permission keys affected"
    )
    
    scope_type: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment="Scope: global, account, workspace"
    )
    
    scope_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        comment="ID of account/workspace for scoped roles"
    )
    
    __table_args__ = (
        Index("ix_role_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_role_audit_role", "role_id", "performed_at"),
        Index("ix_role_audit_affected_user", "affected_user_id", "performed_at"),
        Index("ix_role_audit_grant_revoke", "permission_grant", "performed_at"),
        Index("ix_role_audit_scope", "scope_type", "scope_id", "performed_at"),
        Index("ix_role_audit_recent", "performed_at"),
    )