"""
Workflow Services

Organized workflow services for definition management, execution, analytics, and initialization.

Structure:
- management/: Workflow definitions, templates, authoring
- execution/: Workflow runs, submission, querying  
- analytics/: TAT calculation, audit trails
- initialization/: Set[Any]up and seeding
"""

# Management Services
from .management.definition_service import WorkflowDefinitionService
from .management.template_service import WorkflowTemplateService
from .management.authoring_service import WorkflowAuthoringService

# Execution Services  
from .execution.execution_service import WorkflowExecutionService
from .execution.submission_service import WorkflowSubmissionService
from .execution.query_service import WorkflowQueryService

# Analytics Services
from .analytics.tat_service import TATCalculationService
from .analytics.audit_service import WorkflowAuditService

# Initialization Services
from .initialization.initialization_service import WorkflowInitializationService

# Search Services
from .workflow_search_service import WorkflowSearchService

# Backward compatibility - keep old import paths working
from .management.definition_service import WorkflowDefinitionService as WorkflowService
from typing import Any, Set

__all__ = [
    # Management
    "WorkflowDefinitionService",
    "WorkflowTemplateService", 
    "WorkflowAuthoringService",
    
    # Execution
    "WorkflowExecutionService",
    "WorkflowSubmissionService", 
    "WorkflowQueryService",
    
    # Analytics
    "TATCalculationService",
    "WorkflowAuditService",
    
    # Initialization
    "WorkflowInitializationService",
    
    # Search
    "WorkflowSearchService",
    
    # Backward compatibility
    "WorkflowService"
]