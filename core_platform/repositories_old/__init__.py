"""
Repository Layer

Database access patterns organized by domain.
"""

from .base import BaseRepository

# Core repositories
from .core.account import AccountRepository
from .core.user import UserRepository
from .core.workspace import WorkspaceRepository
from .core.role import UserRoleRepository

# Finance repositories  
from .finance.capex.aop_project import AOPProjectRepository
from .finance.capex.aop_project_year import AOPProjectYearRepository
from .finance.capex.capex_proposal import CapExProposalRepository
from .finance.approval_threshold_repository import ApprovalThresholdRepository

# Workflow repositories
from .workflow.definition import WorkflowDefinitionRepository
from .workflow.run import WorkflowRunRepository

__all__ = [
    # Base
    "BaseRepository",
    
    # Core
    "AccountRepository",
    "UserRepository",
    "WorkspaceRepository",
    "UserRoleRepository",
    
    # Finance
    "AOPProjectRepository",
    "AOPProjectYearRepository",
    "CapExProposalRepository",
    "ApprovalThresholdRepository",
    
    # Workflow
    "WorkflowDefinitionRepository",
    "WorkflowRunRepository",
]