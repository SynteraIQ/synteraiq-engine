"""
Workflow Services - KISS Architecture (4,202 lines)

Clean, organized workflow services following CQRS pattern.

Structure:
- core/: Approver resolution (216 lines)
- definitions/: Workflow definitions + ReactFlow visual builder (1,387 lines)
- execution/: CQRS services - Commands & Queries (2,588 lines)

Services:
- ApproverResolutionService: Domain-agnostic approver resolution
- WorkflowDefinitionService: Workflow schema management
- ReactFlowWorkflowService: Visual workflow builder (n8n-style)
- WorkflowOrchestrationService: Commands (start, pause, resume, cancel)
- WorkflowApprovalService: Commands (approve, reject)
- WorkflowQueryService: Queries (get, list, search, history)
- WorkflowStepTransitionService: Step queries

Cleanup History:
- Deleted: validation/, management/ (empty directories)
- Deleted: analytics/, initialization/, registry/, search/ (orphaned)
- Deleted: EntityValidationService (515 lines, dead code)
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
)

# Core Services
from .core.approver_resolution_service import ApproverResolutionService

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

    # Core
    "ApproverResolutionService",

    # Backward compatibility
    "WorkflowService",
]
