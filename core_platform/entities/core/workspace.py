from __future__ import annotations
from sqlalchemy import Column, String, Boolean, ForeignKey, Index, UniqueConstraint, CheckConstraint, text, JSON, Numeric
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from ..base import BaseEntity
from ..mixins import SoftDeleteMixin, AuditMixin
from typing import Any, List, Optional

class Workspace(BaseEntity, SoftDeleteMixin, AuditMixin):
    """Workspace within an account. Includes soft delete support for safe removal.
    Full audit trail for workspace changes.

    Production Features:
    - Account-scoped unique slug with case-insensitive index
    - Default workspace support per account
    - Cascade delete from parent account
    - Soft delete for safe removal
    - Full audit trail for compliance
    """

    # Audit workspace modifications
    __audit_fields__ = ['name', 'slug', 'is_default', 'description', 'settings', 'type', 'parent_id', 'manager_id', 'annual_budget']
    __tablename__ = "workspaces"

    account_id  = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    name        = Column(String(255), nullable=False)
    slug        = Column(String(100), nullable=False)
    description = Column(String(500))
    is_default  = Column(Boolean, nullable=False, server_default=text("false"))

    # Optional semantic type: 'location' | 'division' | 'business_unit' | 'department' | 'team' | 'function' | 'cost_center'
    type        = Column(String(50), nullable=False, server_default="business_unit")

    # Hierarchy fields
    parent_id   = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True)
    manager_id  = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    annual_budget = Column(Numeric(precision=15, scale=2), nullable=True)

    # Workspace settings - stores all configuration including IQ modules
    # Settings structure: {"iq_modules": ["knowledge_iq", "capex_iq", ...], "theme": "dark", ...}
    settings = Column(JSON, nullable=False, server_default=text("'{}'::jsonb"), comment="Workspace settings and preferences")

    __table_args__ = (
        # Unique constraints
        UniqueConstraint("account_id", "slug", name="uq_workspaces_account_slug"),
        Index("ux_workspaces_account_lower_slug", "account_id", func.lower(slug), unique=True),

        # Performance indexes
        Index("ix_workspaces_account_id", "account_id"),
        Index("ix_workspaces_name", "name"),
        Index("ix_workspaces_created_at", "created_at"),
        Index("ix_workspaces_parent_id", "parent_id"),
        Index("ix_workspaces_manager_id", "manager_id"),
        Index("ix_workspaces_type", "type"),

        # Regular indexes
        Index("ix_workspaces_default", "account_id", "is_default"),
        Index("ix_workspaces_active", "account_id", "deleted_at"),

        # Check constraints
        CheckConstraint("length(slug) >= 2", name="ck_workspaces_slug_min_length"),
        CheckConstraint("length(name) >= 2", name="ck_workspaces_name_min_length"),
        CheckConstraint("type IN ('individual', 'business', 'enterprise', 'demo', 'internal', 'location', 'division', 'business_unit', 'department', 'team', 'function', 'cost_center')", name="ck_workspace_type_valid"),

        # Table comment
        {'comment': 'Workspaces for organizing resources within accounts'},
    )

    # Relationships
    account     = relationship("Account", back_populates="workspaces")
    memberships = relationship("WorkspaceMembership", back_populates="workspace", cascade="all, delete-orphan")
    user_roles  = relationship("UserRole", back_populates="workspace", cascade="all, delete-orphan")
    roles       = relationship("Role", back_populates="workspace", cascade="all, delete-orphan")

    # Hierarchy relationships
    parent      = relationship("Workspace", remote_side="Workspace.id", foreign_keys=[parent_id])
    children    = relationship("Workspace", back_populates="parent", foreign_keys=[parent_id])
    manager     = relationship("User", foreign_keys=[manager_id])


    def __repr__(self) -> Any:
        return f"<Workspace id={self.id} account_id={self.account_id} slug={self.slug}>"

    # Hierarchy helper methods
    def is_root(self) -> bool:
        """Check if this workspace is a root workspace (no parent)."""
        return self.parent_id is None

    def get_depth(self) -> int:
        """Get the depth of this workspace in the hierarchy (0 = root)."""
        depth = 0
        current = self
        while current.parent_id is not None:
            depth += 1
            current = current.parent
            if depth > 10:  # Prevent infinite loops
                break
        return depth

    def get_ancestors(self) -> List['Workspace']:
        """Get all ancestor workspaces from root to immediate parent."""
        ancestors = []
        current = self.parent
        while current is not None:
            ancestors.insert(0, current)  # Insert at beginning for root-to-parent order
            current = current.parent
            if len(ancestors) > 10:  # Prevent infinite loops
                break
        return ancestors

    def get_root(self) -> Optional['Workspace']:
        """Get the root workspace of this hierarchy."""
        if self.is_root():
            return self
        ancestors = self.get_ancestors()
        return ancestors[0] if ancestors else None

    def get_path(self) -> List['Workspace']:
        """Get the full path from root to this workspace."""
        path = self.get_ancestors()
        path.append(self)
        return path

    def get_path_names(self) -> List[str]:
        """Get workspace names from root to this workspace."""
        return [ws.name for ws in self.get_path()]

    def is_ancestor_of(self, other: 'Workspace') -> bool:
        """Check if this workspace is an ancestor of another workspace."""
        current = other.parent
        while current is not None:
            if current.id == self.id:
                return True
            current = current.parent
            # Prevent infinite loops
            if current and current.id in [ws.id for ws in other.get_ancestors()[:10]]:
                break
        return False

    def is_descendant_of(self, other: 'Workspace') -> bool:
        """Check if this workspace is a descendant of another workspace."""
        return other.is_ancestor_of(self)

    def get_all_descendants(self) -> List['Workspace']:
        """Get all descendant workspaces recursively."""
        descendants = []

        def collect_descendants(workspace: 'Workspace', visited: set):
            if workspace.id in visited:
                return  # Prevent infinite loops
            visited.add(workspace.id)

            for child in workspace.children:
                descendants.append(child)
                collect_descendants(child, visited)

        collect_descendants(self, set())
        return descendants

    def has_manager(self) -> bool:
        """Check if this workspace has a manager assigned."""
        return self.manager_id is not None

    def has_budget(self) -> bool:
        """Check if this workspace has a budget assigned."""
        return self.annual_budget is not None

    def is_department(self) -> bool:
        """Check if this workspace is a department."""
        return self.type == 'department'
