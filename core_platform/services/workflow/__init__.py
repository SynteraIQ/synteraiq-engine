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
# WorkflowTemplateService - DELETED (template functionality not supported)
from .management.authoring_service import WorkflowAuthoringService
from .management.react_flow_workflow_service import ReactFlowWorkflowService

# Execution Services
from .execution.execution_service import WorkflowExecutionService
from .execution.submission_service import WorkflowSubmissionService
from .execution.query_service import WorkflowQueryService

# Analytics Services - REMOVED (routers never registered)
# from .analytics.tat_service import TATCalculationService  # REMOVED
# from .analytics.audit_service import WorkflowAuditService  # REMOVED

# Initialization Services
from .initialization.initialization_service import WorkflowInitializationService

# Search Services
from .search.workflow_search_service import WorkflowSearchService
from .search.workflow_definition_search_service import WorkflowDefinitionSearchService

# Registry Services
# from .registry.agent_registry_service import AgentRegistryService  # REMOVED - router deleted
# from .registry.domain_registry_service import DomainRegistryService  # REMOVED - router deleted
from .registry.entity_validation_service import EntityValidationService

# Common Services
# from .common.timeline_service import TimelineService  # REMOVED - router deleted
from .common.universal_workflow_service import UniversalWorkflowService

# Approver Resolution (moved from finance/ - it's workflow logic)
from .approver_resolution_service import ApproverResolutionService

# Backward compatibility - keep old import paths working
from .management.definition_service import WorkflowDefinitionService as WorkflowService

__all__ = [
    # Management
    "WorkflowDefinitionService",
    # "WorkflowTemplateService",  # DELETED - template functionality not supported
    "WorkflowAuthoringService",
    "ReactFlowWorkflowService",

    # Execution
    "WorkflowExecutionService",
    "WorkflowSubmissionService",
    "WorkflowQueryService",

    # Analytics - REMOVED (routers never registered)
    # "TATCalculationService",
    # "WorkflowAuditService",

    # Initialization
    "WorkflowInitializationService",

    # Search
    "WorkflowSearchService",
    "WorkflowDefinitionSearchService",

    # Registry
    # "AgentRegistryService",  # REMOVED
    # "DomainRegistryService",  # REMOVED
    "EntityValidationService",

    # Common
    # "TimelineService",  # REMOVED
    "UniversalWorkflowService",

    # Approver Resolution
    "ApproverResolutionService",

    # Backward compatibility
    "WorkflowService"
]
