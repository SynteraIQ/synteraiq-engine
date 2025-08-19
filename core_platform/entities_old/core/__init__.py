"""
Platform Core Entities

Core domain models for the SynteraIQ platform.
"""

# Base classes
from .base import Base, BaseEntity, MinimalEntity
from .mixins import (
    # Base mixins
    TenantScopedMixin, 
    WorkspaceScopedMixin,
    # Combined mixins
    StandardEntityMixin,
    WorkspaceEntityMixin
)

# Account and configurations
from .account import Account

# Workspace
from .workspace import Workspace
# DEFER TO V2: Workspace advanced config
# from .workspace_config import WorkspaceConfig

# Department
from .department import Department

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
    "TenantScopedMixin",
    "WorkspaceScopedMixin",
    # Combined mixins
    "StandardEntityMixin",
    "WorkspaceEntityMixin",

    # Account
    "Account",
    "AccountType",
    "AccountStatus",

    # Workspace
    "Workspace",
    "WorkspaceType",
    
    # Department
    "Department",

    # Users and RBAC
    "User",
    "UserStatus",
    "Role",
    "Permission",
    "UserRole",
    "RoleScope",
    
    # Workflow entities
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
