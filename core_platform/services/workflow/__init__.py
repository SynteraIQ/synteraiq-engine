"""
Workflow Services

Organized workflow services for definition management and execution.

Current Structure:
- definitions/: Workflow definitions and visual workflow builder
- execution/: Workflow runs, querying, and execution
- core/: Core workflow services (universal workflow, approver resolution)
- validation/: Entity validation services
- facade/: Unified workflow submission interface

Note: Cleaned up orphaned directories (analytics, initialization, registry, search)
      and duplicate submission_service.py as part of architecture reorganization.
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
    WorkflowExecutionService       # Legacy (deprecated)
)

# Core Services
from .core.universal_workflow_service import UniversalWorkflowService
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
    "WorkflowExecutionService",  # Legacy (deprecated)

    # Core
    "UniversalWorkflowService",
    "ApproverResolutionService",

    # Validation
    "EntityValidationService",

    # Backward compatibility
    "WorkflowService",
]
