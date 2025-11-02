"""
Workflow Services

Organized workflow services for definition management and execution.

Current Structure:
- management/: Workflow definitions and visual workflow builder
- execution/: Workflow runs, querying, and execution
- common/: Universal workflow service and entity validation
- facade/: Unified workflow submission interface (NEW)
- approver_resolution_service.py: Approver resolution logic

Note: Cleaned up orphaned directories (analytics, initialization, registry, search)
      and duplicate submission_service.py as part of architecture reorganization.
"""

# Management Services
from .management.definition_service import WorkflowDefinitionService
from .management.react_flow_workflow_service import ReactFlowWorkflowService

# Execution Services (CQRS Pattern)
from .execution.execution_service import WorkflowExecutionService  # Commands
from .execution.query_service import WorkflowQueryService  # Queries

# Common Services
from .common.universal_workflow_service import UniversalWorkflowService
from .common.entity_validation_service import EntityValidationService

# Approver Resolution
from .approver_resolution_service import ApproverResolutionService

# Backward compatibility
from .management.definition_service import WorkflowDefinitionService as WorkflowService

__all__ = [
    # Management
    "WorkflowDefinitionService",
    "ReactFlowWorkflowService",

    # Execution (CQRS)
    "WorkflowExecutionService",
    "WorkflowQueryService",

    # Common
    "EntityValidationService",
    "UniversalWorkflowService",

    # Approver Resolution
    "ApproverResolutionService",

    # Backward compatibility
    "WorkflowService",
]
