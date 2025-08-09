import enum
from sqlalchemy import Column, ForeignKey, DateTime, UniqueConstraint, CheckConstraint, String, Enum, Boolean
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity


class RoleScope(str, enum.Enum):
    """Defines the scope level of a role assignment"""
    GLOBAL = "global"      # Platform-wide (super admin)
    ACCOUNT = "account"    # Account-wide
    WORKSPACE = "workspace"  # Workspace-specific


class UserRole(BaseEntity):
    """Maps users to roles with specific scopes"""
    __tablename__ = "user_roles"
    __table_args__ = (
        # Ensure a user has only one instance of a role per scope
        UniqueConstraint(
            "user_id", "role_id", "account_id", "workspace_id",
            name="uq_user_role_scope"
        ),
        # Ensure scope matches the assignment
        CheckConstraint(
            """
            (scope = 'global' AND account_id IS NULL AND workspace_id IS NULL) OR
            (scope = 'account' AND account_id IS NOT NULL AND workspace_id IS NULL) OR
            (scope = 'workspace' AND account_id IS NOT NULL AND workspace_id IS NOT NULL)
            """,
            name="ck_user_role_scope_validity"
        ),
    )
    
    # Core fields
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id"), nullable=False, index=True)
    
    # Scope fields (null = not applicable for that scope)
    scope = Column(String(20), nullable=False)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=True, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=True, index=True)
    
    # Assignment metadata
    assigned_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    granted_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)  # Alias for assigned_by
    granted_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="user_roles", foreign_keys=[user_id])
    role = relationship("Role", back_populates="user_roles")
    account = relationship("Account")
    workspace = relationship("Workspace")
    assigned_by_user = relationship("User", foreign_keys=[assigned_by])