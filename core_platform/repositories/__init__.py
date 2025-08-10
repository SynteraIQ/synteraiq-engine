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

# Workflow repositories
from .workflow.definition import WorkflowDefinitionRepository
from .workflow.run import WorkflowRunRepository
from .workflow.template import WorkflowTemplateRepository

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
    
    # Workflow
    "WorkflowDefinitionRepository",
    "WorkflowRunRepository",
    "WorkflowTemplateRepository",
]