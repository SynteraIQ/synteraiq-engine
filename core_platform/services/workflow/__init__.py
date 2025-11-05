"""
Workflow Services - Clean Architecture

Clean, organized workflow services following CQRS pattern.

Structure:
- core/: Approver resolution
- definitions/: Workflow definitions + ReactFlow visual builder
- execution/: CQRS services - Commands & Queries

Services:
- ApproverResolutionService: Domain-agnostic approver resolution
- WorkflowDefinitionService: Workflow schema management
- ReactFlowWorkflowService: Visual workflow builder (n8n-style)
- WorkflowOrchestrationService: Workflow commands (start, pause, resume, cancel)
- WorkflowStepOrchestrationService: Step commands (approve, reject, hold, release) - Temporal-first
- WorkflowQueryService: Queries (get, list, search, history)
- WorkflowStepTransitionService: Step queries

Cleanup History:
- Deleted: WorkflowApprovalService (907 lines, database-first logic)
- Deleted: validation/, management/ (empty directories)
- Deleted: analytics/, initialization/, registry/, search/ (orphaned)
"""

# Definition Services
from .definitions.definition_service import WorkflowDefinitionService
from .definitions.react_flow_workflow_service import ReactFlowWorkflowService

# Execution Services (CQRS Pattern - Temporal-First)
from .execution import (
    WorkflowOrchestrationService,     # Commands: Start, pause, resume, cancel workflows
    WorkflowStepOrchestrationService, # Commands: Approve, reject, hold, release steps (NEW!)
    WorkflowQueryService,             # Queries: Get, list, search
    WorkflowStepTransitionService,    # Queries: Get steps, transitions
)

# Core Services
from .core.approver_resolution_service import ApproverResolutionService

# Backward compatibility
from .definitions.definition_service import WorkflowDefinitionService as WorkflowService

__all__ = [
    # Definitions
    "WorkflowDefinitionService",
    "ReactFlowWorkflowService",

    # Execution (CQRS - Temporal-First)
    "WorkflowOrchestrationService",
    "WorkflowStepOrchestrationService",
    "WorkflowQueryService",
    "WorkflowStepTransitionService",

    # Core
    "ApproverResolutionService",

    # Backward compatibility
    "WorkflowService",
]
