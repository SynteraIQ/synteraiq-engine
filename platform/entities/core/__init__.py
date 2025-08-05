"""
Platform Core Entities

Core domain models for the SynteraIQ platform.
"""

# Base classes
from .base import Base, BaseEntity
from .mixins import SoftDeleteMixin, TenantScopedMixin

# Account and configurations
from .account import Account, AccountType, AccountStatus
from .account_ai_config import AccountAIConfig
from .account_compliance_config import AccountComplianceConfig
from .account_integration_config import AccountIntegrationConfig
from .account_security_config import AccountSecurityConfig
from .account_workflow_config import AccountWorkflowConfig

# Workspace
from .workspace import Workspace, WorkspaceType

# Users and RBAC
from .user import User, UserStatus
from .role import Role
from .permission import Permission
from .user_role import UserRole, RoleScope

__all__ = [
    # Base
    "Base",
    "BaseEntity",
    "SoftDeleteMixin",
    "TenantScopedMixin",
    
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
    
    # Users and RBAC
    "User",
    "UserStatus",
    "Role",
    "Permission",
    "UserRole",
    "RoleScope",
]