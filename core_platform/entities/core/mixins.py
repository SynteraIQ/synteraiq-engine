from sqlalchemy import Column, ForeignKey, Index, ForeignKeyConstraint
from sqlalchemy.dialects.postgresql import UUID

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

# ----------------------------------------------------------------------------
# COMBINED MIXINS
# ----------------------------------------------------------------------------

class StandardEntityMixin(TenantScopedMixin):
    """
    For account-scoped entities (no workspace).
    Combine with BaseEntity: id/timestamps/created_by/updated_by.
    Examples: AccountSettings, BillingPlan, SSOConfig.
    """
    pass

class WorkspaceEntityMixin(TenantScopedMixin, WorkspaceScopedMixin):
    """
    For workspace-scoped business entities.
    Combine with BaseEntity for most CapEx data:
    Department, AOPProject, Proposal, ApprovalStep, Rules, etc.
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
