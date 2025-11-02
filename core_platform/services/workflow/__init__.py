"""
Workflow Services

Organized workflow services for definition management, execution, analytics, and more.

Structure:
- management/: Workflow definitions, templates, authoring, builder
- execution/: Workflow runs, submission, querying, approval, executor
- analytics/: TAT calculation, audit trails, workflow analytics
- initialization/: Setup and seeding
- registry/: Agent registry, domain registry, entity validation
- search/: Workflow and workflow definition search
- common/: Timeline, universal workflow service (shared utilities)
"""

# Management Services
from .management.definition_service import WorkflowDefinitionService
from .management.react_flow_workflow_service import ReactFlowWorkflowService
# WorkflowAuthoringService - DELETED (consolidated into WorkflowDefinitionService)
# WorkflowTemplateService - DELETED (template functionality not supported)

# Execution Services (CQRS Pattern)
from .execution.execution_service import WorkflowExecutionService  # Commands
from .execution.query_service import WorkflowQueryService  # Queries
# WorkflowSubmissionService - MOVED to services/finance/capex/ (CapEx-specific)

# Analytics Services - REMOVED (routers never registered)
# from .analytics.tat_service import TATCalculationService  # REMOVED
# from .analytics.audit_service import WorkflowAuditService  # REMOVED

# Initialization Services - DELETED (deprecated, used templates)
# from .initialization.initialization_service import WorkflowInitializationService  # DELETED

# Search Services - DELETED (consolidated into main services)
# from .search.workflow_search_service import WorkflowSearchService  # DELETED - use WorkflowExecutionService.list_workflow_runs()
# from .search.workflow_definition_search_service import WorkflowDefinitionSearchService  # DELETED - use WorkflowDefinitionService.list_definitions()

# Common Services
# from .common.timeline_service import TimelineService  # REMOVED - router deleted
from .common.universal_workflow_service import UniversalWorkflowService
from .common.entity_validation_service import EntityValidationService

# Approver Resolution (moved from finance/ - it's workflow logic)
from .approver_resolution_service import ApproverResolutionService

# Backward compatibility - keep old import paths working
from .management.definition_service import WorkflowDefinitionService as WorkflowService

__all__ = [
    # Management
    "WorkflowDefinitionService",  # Generic CRUD + lifecycle (consolidated from AuthoringService)
    "ReactFlowWorkflowService",   # Visual workflow builder (React Flow)
    # "WorkflowAuthoringService",  # DELETED - consolidated into WorkflowDefinitionService
    # "WorkflowTemplateService",  # DELETED - template functionality not supported

    # Execution (CQRS)
    "WorkflowExecutionService",  # Commands
    "WorkflowQueryService",      # Queries
    # "WorkflowSubmissionService",  # MOVED to services/finance/capex/

    # Analytics - REMOVED (routers never registered)
    # "TATCalculationService",
    # "WorkflowAuditService",

    # Initialization - DELETED (deprecated, used templates)
    # "WorkflowInitializationService",  # DELETED

    # Search - DELETED (consolidated into main services)
    # "WorkflowSearchService",  # DELETED - use WorkflowExecutionService.list_workflow_runs()
    # "WorkflowDefinitionSearchService",  # DELETED - use WorkflowDefinitionService.list_definitions()

    # Entity Validation
    "EntityValidationService",

    # Common
    # "TimelineService",  # REMOVED
    "UniversalWorkflowService",

    # Approver Resolution
    "ApproverResolutionService",

    # Backward compatibility
    "WorkflowService"
]
