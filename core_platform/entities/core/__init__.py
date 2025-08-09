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
from .account import Account, AccountType, AccountStatus
# MVP configs only
from .account_security_config import AccountSecurityConfig
from .account_workflow_config import AccountWorkflowConfig

# DEFER TO V2: Advanced configurations
# from .account_ai_config import AccountAIConfig
# from .account_compliance_config import AccountComplianceConfig
# from .account_integration_config import AccountIntegrationConfig

# Workspace
from .workspace import Workspace, WorkspaceType
# DEFER TO V2: Workspace advanced config
# from .workspace_config import WorkspaceConfig

# Users and RBAC
from .user import User, UserStatus
from .role import Role
from .permission import Permission
from .user_role import UserRole, RoleScope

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
    AgentType,
    ExecutionMode,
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
    # MVP configs only
    "AccountSecurityConfig",
    "AccountWorkflowConfig",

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
    "AgentType",
    "ExecutionMode",
    "ApprovalDecision",
]
