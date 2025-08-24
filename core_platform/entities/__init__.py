"""
Entity module for SynteraIQ platform.

Provides base classes, mixins, and entity definitions.
"""

from .base import Base, BaseEntity, MinimalEntity
from .enums import AccountType, AccountStatus, UserStatus, Currency, validate_enum

# Core entities
from .core.account import Account
from .core.user import User
from .core.workspace import Workspace
from .core.department import Department

# Membership entities
from .core.memberships import AccountMembership, WorkspaceMembership

# RBAC entities
from .core.rbac import Role, Permission, RolePermission, UserRole

# Workflow entities  
from .workflow import WorkflowDefinition, WorkflowRun, StepRun

# Finance entities
from .finance.capex import (
    AOPProject, AOPProjectYear,
    CapExProposal, CapExAttachment,
    CapExApprovalHistory, ApprovalThreshold
)

__all__ = [
    # Base classes
    "Base", "BaseEntity", "MinimalEntity",
    # Enums
    "AccountType", "AccountStatus", "UserStatus", "Currency", "validate_enum",
    # Core entities
    "Account", "User", "Workspace", "Department",
    # Memberships
    "AccountMembership", "WorkspaceMembership",
    # RBAC
    "Role", "Permission", "RolePermission", "UserRole",
    # Workflow
    "WorkflowDefinition", "WorkflowRun", "StepRun",
    # Finance
    "AOPProject", "AOPProjectYear",
    "CapExProposal", "CapExAttachment",
    "CapExApprovalHistory", "ApprovalThreshold",
]