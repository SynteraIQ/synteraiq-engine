"""
Platform Core Entities

Core domain models for the SynteraIQ platform.
"""

# Base classes
from .base import Base, BaseEntity
from .mixins import SoftDeleteMixin, TenantScopedMixin, VersionedEntityMixin

# Account and configurations
from .account import Account, AccountType, AccountStatus
from .account_ai_config import AccountAIConfig
from .account_compliance_config import AccountComplianceConfig
from .account_integration_config import AccountIntegrationConfig
from .account_security_config import AccountSecurityConfig
from .account_workflow_config import AccountWorkflowConfig

# Workspace
from .workspace import Workspace, WorkspaceType
from .workspace_config import WorkspaceConfig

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
    "SoftDeleteMixin",
    "TenantScopedMixin",
    "VersionedEntityMixin",

    # Account
    "Account",
    "AccountType",
    "AccountStatus",
    "AccountAIConfig",
    "AccountComplianceConfig",
    "AccountIntegrationConfig",
    "AccountSecurityConfig",
    "AccountWorkflowConfig",

    # Workspace
    "Workspace",
    "WorkspaceType",
    "WorkspaceConfig",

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
