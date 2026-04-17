"""
Repository layer for data access.

Provides a clean abstraction over database operations with:
- Base repository with common CRUD operations
- Audited repository with automatic audit trail
- Cached repository patterns where applicable
- Domain-specific repositories for each entity
"""

from .base_repository import BaseRepository
from .core.audited import AuditedRepository

# Core repositories
from .core.account import AccountRepository
from .core.user import UserRepository
from .core.workspace import WorkspaceRepository
from .core.department import DepartmentRepository

# Membership repositories
from .core.account_membership import AccountMembershipRepository
from .core.workspace_membership import WorkspaceMembershipRepository
from .core.department_membership import DepartmentMembershipRepository

# RBAC repositories
from .core.permission import PermissionRepository
from .core.role import RoleRepository
from .core.user_role import UserRoleRepository

# Playbook repositories
from .playbook_repository import PlaybookRepository

# Finance repositories
from .finance.capex import CapExProposalRepository

# Workflow repositories
from .workflow.definition import WorkflowDefinitionRepository
from .workflow.run import WorkflowRunRepository
from .workflow.step_run import StepRunRepository


__all__ = [
    # Base classes
    "BaseRepository",
    "AuditedRepository",
   
    # Core repositories
    "AccountRepository",
    "UserRepository",
    "WorkspaceRepository",
    "DepartmentRepository",

    # Membership repositories
    "AccountMembershipRepository",
    "DepartmentMembershipRepository",

    # RBAC repositories
    "PermissionRepository",
    "RoleRepository",
    "UserRoleRepository",

    # Playbook repositories
    "PlaybookRepository",

    # Finance repositories
    "CapExProposalRepository",

    # Workflow repositories
    "WorkflowDefinitionRepository",
    "WorkflowRunRepository",
    "StepRunRepository"
   
]
