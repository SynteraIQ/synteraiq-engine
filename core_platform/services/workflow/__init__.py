"""
Workflow Services

Organized workflow services for definition management and execution.

Current Structure:
- definitions/: Workflow definitions and visual workflow builder
- execution/: Workflow runs, querying, and execution
- common/: Universal workflow service and approver resolution
- validation/: Entity validation services
- facade/: Unified workflow submission interface (NEW)

Note: Cleaned up orphaned directories (analytics, initialization, registry, search)
      and duplicate submission_service.py as part of architecture reorganization.
"""

# Definition Services
from .definitions.definition_service import WorkflowDefinitionService
from .definitions.react_flow_workflow_service import ReactFlowWorkflowService

# Execution Services (CQRS Pattern)
from .execution.execution_service import WorkflowExecutionService  # Commands
from .execution.query_service import WorkflowQueryService  # Queries

# Common Services
from .common.universal_workflow_service import UniversalWorkflowService
from .common.approver_resolution_service import ApproverResolutionService

# Validation Services
from .validation.entity_validation_service import EntityValidationService

# Backward compatibility
from .definitions.definition_service import WorkflowDefinitionService as WorkflowService

__all__ = [
    # Definitions
    "WorkflowDefinitionService",
    "ReactFlowWorkflowService",

    # Execution (CQRS)
    "WorkflowExecutionService",
    "WorkflowQueryService",

    # Common
    "EntityValidationService",
    "UniversalWorkflowService",
    "ApproverResolutionService",

    # Backward compatibility
    "WorkflowService",
]
