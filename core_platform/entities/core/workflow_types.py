"""
Workflow types module.

Re-exports workflow entities and types for backward compatibility.
"""

# Import from the actual workflow entities location
from ..workflow.workflow_run import WorkflowRun, RunStatus
from ..workflow.step_run import StepRun, StepStatus  
from ..workflow.workflow_definition import WorkflowDefinition

# Create aliases for backward compatibility
WorkflowStatus = RunStatus  # Alias for WorkflowDefinitionStatus

__all__ = [
    "WorkflowRun",
    "RunStatus",
    "StepRun", 
    "StepStatus",
    "WorkflowDefinition",
    "WorkflowStatus"
]