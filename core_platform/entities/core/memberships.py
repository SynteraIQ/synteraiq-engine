from __future__ import annotations
from sqlalchemy import Column, String, ForeignKey, Index, UniqueConstraint, DateTime, CheckConstraint, text
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from ..base import BaseEntity, Base
from ..mixins import SoftDeleteMixin, AuditMixin
from core_platform.constants import (
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_INVITED,
    MEMBERSHIP_STATUS_SUSPENDED,
    MembershipStatus,
    validate_value
)


class AccountMembership(BaseEntity, SoftDeleteMixin, AuditMixin):
    """User-Account membership tracking.
    Manages user relationships with accounts including status and metadata.
    Full audit trail for compliance and soft delete for recovery.
    
    Production Features:
    - Unique user per account with composite constraint
    - Account-scoped username with case-insensitive uniqueness
    - Status tracking with check constraints
    - Soft delete for membership recovery
    - Full audit trail for compliance
    - JSONB metadata for flexible attributes
    """
    
    # Audit membership changes for compliance
    __audit_fields__ = ['status', 'role_hint', 'username', 'display_name_override']
    __tablename__ = "account_memberships"

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    user_id    = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),    nullable=False)

    # Per-account identity knobs (scoped to the account)
    username   = Column(String(100), nullable=True)   # optional; account-scoped
    display_name_override = Column(String(255), nullable=True)

    role_hint = Column(String(64))  # optional display-only hint
    status    = Column(String(32), nullable=False, server_default=text("'active'"))
    attributes = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        # Unique constraints
        UniqueConstraint("account_id", "user_id", name="uq_account_memberships_account_user"),
        Index("ux_account_memberships_account_lower_username",
              "account_id", text("lower(username)"), unique=True),
        
        # Performance indexes
        Index("ix_account_memberships_account_id", "account_id"),
        Index("ix_account_memberships_user_id", "user_id"),
        Index("ix_account_memberships_status", "status"),
        Index("ix_account_memberships_created_at", "created_at"),
        
        # Regular index for active memberships
        Index("ix_account_memberships_active", "account_id", "status", "deleted_at"),
        
        # Check constraints
        CheckConstraint("status in ('active','invited','suspended')", name="ck_account_memberships_status_known"),
        
        # Table comment
        {'comment': 'Maps users to accounts with membership metadata'},
    )

    account = relationship("Account", back_populates="memberships", foreign_keys=[account_id])
    user    = relationship("User", back_populates="account_memberships", foreign_keys=[user_id])

class WorkspaceMembership(Base):
    """User-Workspace membership tracking.
    Pure association table with minimal metadata.
    
    Production Features:
    - Composite primary key for unique membership
    - Cascade delete from parent entities
    - Status tracking for active/inactive members
    - Audit fields for tracking changes
    - JSONB metadata for flexible attributes
    """
    __tablename__ = "workspace_memberships"

    # Composite PK (pure association table)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    user_id      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),      primary_key=True)

    # Timestamps & audit (explicit here since no BaseEntity)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    joined_at  = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    created_by = Column(UUID(as_uuid=True), nullable=True, index=True,
                        comment="User ID who created this record (no FK constraint)")
    updated_by = Column(UUID(as_uuid=True), nullable=True, index=True,
                        comment="User ID who updated this record (no FK constraint)")

    status = Column(String(32), nullable=False, server_default=text("'active'"))
    attributes = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        # Performance indexes
        Index("ix_ws_memberships_workspace_id", "workspace_id"),
        Index("ix_ws_memberships_user_id", "user_id"),
        Index("ix_ws_memberships_status", "status"),
        Index("ix_ws_memberships_joined_at", "joined_at"),
        
        # Regular index for active memberships
        Index("ix_ws_memberships_active", "workspace_id", "status"),
        
        # Check constraints
        CheckConstraint("status in ('active','invited','suspended')", name="ck_ws_memberships_status_known"),
        
        # Table comment
        {'comment': 'Maps users to workspaces within accounts'},
    )

    workspace = relationship("Workspace", back_populates="memberships", foreign_keys=[workspace_id])
    user      = relationship("User", back_populates="workspace_memberships", foreign_keys=[user_id])
