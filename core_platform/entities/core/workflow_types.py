"""
Workflow System Enums and Imports

Central location for workflow-related enumerations and entity imports.
The actual entity definitions are organized under core/engine/ for clarity.
"""

# Import all workflow entities
from .workflow import (
    WorkflowTemplate,
    WorkflowDefinition,
    WorkflowRun,
    StepRun
)

# Import shared enums
from core_platform.entities.enums import (
    WorkflowStatus,
    StepStatus,
    StepType,
    ApprovalStatus,
    ApprovalType
)

# Alias for backward compatibility
RunStatus = WorkflowStatus  # RunStatus is same as WorkflowStatus
ApprovalDecision = ApprovalStatus  # ApprovalDecision is same as ApprovalStatus


# Export everything
__all__ = [
    # Entities (imported from engine)
    "WorkflowTemplate",
    "WorkflowDefinition",
    "WorkflowRun",
    "StepRun",
    
    # Enums
    "WorkflowStatus",
    "RunStatus",
    "StepStatus",
    "StepType",
    "AgentType",
    "ExecutionMode",
    "ApprovalDecision",
]