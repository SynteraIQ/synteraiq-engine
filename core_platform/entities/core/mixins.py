from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.postgresql import UUID


# ============================================================================
# BASE MIXINS - Single responsibility mixins  
# ============================================================================

class TenantScopedMixin:
    """Adds tenant scoping for multi-tenant entities."""
    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True
    )


class WorkspaceScopedMixin:
    """
    Adds workspace scoping for entities that belong to a specific workspace.
    Note: Entities with this mixin should also have TenantScopedMixin for account isolation.
    """
    workspace_id = Column(
        UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True
    )


# ============================================================================
# COMBINED MIXINS - Common patterns for convenience
# ============================================================================

class StandardEntityMixin(TenantScopedMixin):
    """
    Standard entity pattern for most business entities.
    Combines with BaseEntity to provide: account_id
    (BaseEntity already has: id, created_at, updated_at, created_by, updated_by)
    
    Use for: User, Workspace, Project, etc.
    """
    pass


class WorkspaceEntityMixin(TenantScopedMixin, WorkspaceScopedMixin):
    """
    For entities that belong to a specific workspace.
    Combines with BaseEntity to provide: account_id, workspace_id
    
    Use for: WorkspaceProject, WorkspaceTask, etc.
    """
    pass