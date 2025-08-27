from __future__ import annotations
from typing import Optional
from datetime import datetime, timezone
from uuid import UUID as UUID_TYPE

from sqlalchemy import Column, ForeignKey, Index, ForeignKeyConstraint, String, DateTime, text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.ext.hybrid import hybrid_property

from .audit import VersionedEntityMixin

# ----------------------------------------------------------------------------
# BASE MIXINS
# ----------------------------------------------------------------------------

class TenantScopedMixin:
    """Adds tenant scoping for multi-tenant entities (Account boundary)."""
    account_id = Column(
        UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False, index=True,
        comment="Tenant/Account owner"
    )

class WorkspaceScopedMixin:
    """
    Adds workspace scoping (logical unit under Account).
    Must be used together with TenantScopedMixin to remain safe.
    """
    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=False, index=True,
        comment="Workspace within an account"
    )

class SoftDeleteMixin:
    """
    Soft delete with tombstone pattern.
    Tracks deletion timestamp, user, and reason.
    """
    
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="Soft delete timestamp"
    )
    
    deleted_by: Mapped[Optional[UUID_TYPE]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who deleted this record"
    )
    
    delete_reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for deletion"
    )
    
    @hybrid_property
    def is_deleted(self) -> bool:
        """Check if record is soft deleted."""
        return self.deleted_at is not None
    
    @hybrid_property
    def is_active(self) -> bool:
        """Check if record is active (not deleted)."""
        return self.deleted_at is None
    
    def soft_delete(
        self,
        user_id: Optional[UUID_TYPE] = None,
        reason: Optional[str] = None
    ) -> None:
        """Soft delete this record."""
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = user_id
        if reason:
            self.delete_reason = reason[:500]
    
    def restore(self, user_id: Optional[UUID_TYPE] = None) -> None:
        """Restore this soft-deleted record."""
        self.deleted_at = None
        self.deleted_by = None
        self.delete_reason = None
        
        if hasattr(self, 'updated_by'):
            self.updated_by = user_id
        if hasattr(self, 'updated_at'):
            self.updated_at = datetime.now(timezone.utc)

# ----------------------------------------------------------------------------
# COMBINED MIXINS
# ----------------------------------------------------------------------------

class StandardEntityMixin(TenantScopedMixin, SoftDeleteMixin):
    """
    For account-scoped entities (no workspace).
    Combine with BaseEntity: id/timestamps/created_by/updated_by.
    Includes soft delete capability.
    Examples: AccountSettings, BillingPlan, SSOConfig.
    """
    pass

class WorkspaceEntityMixin(TenantScopedMixin, WorkspaceScopedMixin, SoftDeleteMixin):
    """
    For workspace-scoped business entities.
    Combine with BaseEntity for most CapEx data:
    Department, AOPProject, Proposal, ApprovalStep, Rules, etc.
    Includes soft delete capability.
    """
    # Enforce (workspace_id, account_id) integrity against workspaces table.
    __table_args__ = (
        # Assumes workspaces has UNIQUE(id, account_id)
        ForeignKeyConstraint(
            ["workspace_id", "account_id"],
            ["workspaces.id", "workspaces.account_id"],
            name="fk_ws_entity_ws_account"
        ),
        # Common hot-path index for filters and dashboards
        Index("ix_ws_entity_account_workspace", "account_id", "workspace_id"),
    )

class VersionedBusinessEntityMixin(TenantScopedMixin, SoftDeleteMixin, VersionedEntityMixin):
    """
    For critical business entities needing version control.
    Includes soft delete for managing version lifecycle.
    Provides version, version_tag, is_current fields.
    Examples: CapExProposal, Contract, WorkflowDefinition, WorkflowTemplate.
    """
    pass
