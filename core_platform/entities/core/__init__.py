"""
Platform Core Entities

Core domain models for the SynteraIQ platform.
"""

# Base classes
from .base import Base, BaseEntity, MinimalEntity
from .mixins import (
    # Base mixins
    SoftDeleteMixin, 
    TenantScopedMixin, 
    WorkspaceScopedMixin, 
    VersionedEntityMixin,
    # Combined mixins
    StandardEntityMixin,
    WorkspaceEntityMixin,
    VersionedBusinessEntityMixin
)

# Account and configurations
from .account import Account

# Workspace
from .workspace import Workspace
# DEFER TO V2: Workspace advanced config
# from .workspace_config import WorkspaceConfig

# Users and RBAC
from .user import User
from .role import Role
from .permission import Permission
from .user_role import UserRole

# Import enums from centralized location
from core_platform.entities.enums import (
    AccountType, AccountStatus,
    WorkspaceType,
    UserStatus,
    RoleScope
)

# Workflow entities and types
from .workflow_types import (
    WorkflowTemplate,
    WorkflowDefinition,
    WorkflowRun,
    StepRun,
    WorkflowStatus,
    RunStatus,
    StepStatus,
    StepType,
    ApprovalDecision
)

__all__ = [
    # Base
    "Base",
    "BaseEntity",
    "MinimalEntity",
    # Base mixins
    "SoftDeleteMixin",
    "TenantScopedMixin",
    "WorkspaceScopedMixin",
    "VersionedEntityMixin",
    # Combined mixins
    "StandardEntityMixin",
    "WorkspaceEntityMixin",
    "VersionedBusinessEntityMixin",

    # Account
    "Account",
    "AccountType",
    "AccountStatus",

    # Workspace
    "Workspace",
    "WorkspaceType",

    # Users and RBAC
    "User",
    "UserStatus",
    "Role",
    "Permission",
    "UserRole",
    "RoleScope",
    
    # Workflow entities
    "WorkflowTemplate",
    "WorkflowDefinition",
    "WorkflowRun",
    "StepRun",
    
    # Workflow types/enums
    "WorkflowStatus",
    "RunStatus",
    "StepStatus",
    "StepType",
    "ApprovalDecision",
]
