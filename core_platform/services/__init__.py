"""
Core Platform Services

Business logic layer with proper separation of concerns.
All services use AsyncSession and repositories for data access.
"""

from .base import BaseService, CRUDService

# Core services
from .core import AccountService, AuthService

# Finance services
from .finance import *
from .finance.capex import *

# Workflow services
from .workflow import *

__all__ = [
    # Base classes
    "BaseService",
    "CRUDService",
    
    # Core services
    "AccountService",
    "AuthService",
    
    # Finance services
    "FinanceConfigService",
    "get_finance_config_service",
    "CurrencyService",
    
    # CapEx services
    "CapExProposalService",
    "AOPProjectService", 
    "AOPUploadService",
    "AOPDashboardService",
    "CapExRuleEvaluator",
    
    # Workflow services
    "WorkflowService",
    "WorkflowAuthoringService",
    "WorkflowExecutionService",
    "WorkflowTemplateLoader",
    "SimpleCapExWorkflowService",
]