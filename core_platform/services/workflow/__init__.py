"""
Workflow Services

Organized workflow services for definition management and execution.

KISS Architecture (Simplified):
- definitions/: Workflow definitions and visual workflow builder (ReactFlow)
- execution/: Workflow runs, querying, and execution (CQRS pattern)
- core/: Core workflow services (approver resolution)
- validation/: Entity validation services

Note: Removed UniversalWorkflowService and unnecessary facade layer as part of KISS cleanup.
      WorkflowExecutionService retained (still used by workflow execution router).
"""

# Definition Services
from .definitions.definition_service import WorkflowDefinitionService
from .definitions.react_flow_workflow_service import ReactFlowWorkflowService

# Execution Services (CQRS Pattern)
from .execution import (
    WorkflowOrchestrationService,  # Commands: Start, pause, resume, cancel
    WorkflowApprovalService,       # Commands: Approve, reject
    WorkflowQueryService,          # Queries: Get, list, search
    WorkflowStepTransitionService, # Queries: Get steps, transitions
    WorkflowExecutionService,      # Legacy - still used by workflow execution router
)

# Core Services
from .core.approver_resolution_service import ApproverResolutionService

# Validation Services
from .validation.entity_validation_service import EntityValidationService

# Backward compatibility
from .definitions.definition_service import WorkflowDefinitionService as WorkflowService

__all__ = [
    # Definitions
    "WorkflowDefinitionService",
    "ReactFlowWorkflowService",

    # Execution (CQRS)
    "WorkflowOrchestrationService",
    "WorkflowApprovalService",
    "WorkflowQueryService",
    "WorkflowStepTransitionService",
    "WorkflowExecutionService",  # Legacy - still used

    # Core
    "ApproverResolutionService",

    # Validation
    "EntityValidationService",

    # Backward compatibility
    "WorkflowService",
]
