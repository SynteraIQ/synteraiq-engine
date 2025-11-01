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
from .management.workflow_builder_service import WorkflowBuilderService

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
from .search.workflow_search_service import WorkflowSearchService
from .search.workflow_definition_search_service import WorkflowDefinitionSearchService

# Registry Services
from .registry.agent_registry_service import AgentRegistryService
from .registry.domain_registry_service import DomainRegistryService
from .registry.entity_validation_service import EntityValidationService

# Common Services
from .common.timeline_service import TimelineService
from .common.universal_workflow_service import UniversalWorkflowService

# Backward compatibility - keep old import paths working
from .management.definition_service import WorkflowDefinitionService as WorkflowService

__all__ = [
    # Management
    "WorkflowDefinitionService",
    # "WorkflowTemplateService",  # DELETED - template functionality not supported
    "WorkflowAuthoringService",
    "WorkflowBuilderService",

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
    "WorkflowDefinitionSearchService",

    # Registry
    "AgentRegistryService",
    "DomainRegistryService",
    "EntityValidationService",

    # Common
    "TimelineService",
    "UniversalWorkflowService",

    # Backward compatibility
    "WorkflowService"
]
