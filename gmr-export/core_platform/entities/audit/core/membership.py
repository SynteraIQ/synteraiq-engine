"""
Audit logs for membership entities.

Tracks all changes to account and workspace memberships.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import String, Boolean, Index, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class AccountMembershipAuditLog(BaseAuditLog):
    """
    Audit log for AccountMembership entities.
    
    Tracks user additions/removals from accounts.
    """
    __tablename__ = "account_membership_audit_logs"
    
    # Membership-specific fields
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Account involved in membership"
    )
    
    member_user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="User being added/removed"
    )
    
    member_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="User email at time of action"
    )
    
    role_assigned: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Role assigned to the user"
    )
    
    is_primary: Mapped[Optional[bool]] = mapped_column(
        Boolean,
        nullable=True,
        comment="Whether this was primary account membership"
    )
    
    invitation_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Invitation status (pending, accepted, expired)"
    )
    
    invited_by: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who sent the invitation"
    )
    
    removal_reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for membership removal"
    )
    
    __table_args__ = (
        Index("ix_account_membership_audit_entity", "entity_id", "performed_at"),
        Index("ix_account_membership_audit_account", "account_id", "performed_at"),
        Index("ix_account_membership_audit_member", "member_user_id", "performed_at"),
        Index("ix_account_membership_audit_action", "action", "performed_at"),
        {"comment": "Audit trail for account membership changes"}
    )


class WorkspaceMembershipAuditLog(BaseAuditLog):
    """
    Audit log for WorkspaceMembership entities.
    
    Tracks user additions/removals from workspaces.
    """
    __tablename__ = "workspace_membership_audit_logs"
    
    # Membership-specific fields
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Workspace involved in membership"
    )
    
    workspace_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Workspace name at time of action"
    )
    
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Parent account"
    )
    
    member_user_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="User being added/removed"
    )
    
    member_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="User email at time of action"
    )
    
    role_assigned: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Workspace role assigned"
    )
    
    permissions_granted: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="List of permissions granted"
    )
    
    access_level: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Access level (admin, member, viewer)"
    )
    
    is_active: Mapped[Optional[bool]] = mapped_column(
        Boolean,
        nullable=True,
        comment="Whether membership was active"
    )
    
    invited_by: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who invited to workspace"
    )
    
    removal_reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for removal from workspace"
    )
    
    __table_args__ = (
        Index("ix_workspace_membership_audit_entity", "entity_id", "performed_at"),
        Index("ix_workspace_membership_audit_workspace", "workspace_id", "performed_at"),
        Index("ix_workspace_membership_audit_member", "member_user_id", "performed_at"),
        Index("ix_workspace_membership_audit_account", "account_id", "performed_at"),
        {"comment": "Audit trail for workspace membership changes"}
    )