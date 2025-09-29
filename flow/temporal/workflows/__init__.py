"""
Temporal workflow definitions.

Workflows orchestrate activities to accomplish business logic.
"""

from flow.temporal.workflows.conductor_workflow import (
    ConductorWorkflow,
    StepWorkflow as ConductorStepWorkflow,
    ConductorInput,
    ConductorResult,
    StepResult as ConductorStepResult,
    StepDefinition,
    StepGroup,
    WorkflowDefinition,
    StepStatus as ConductorStepStatus,
    GroupExecutionMode,
    # Legacy exports for backward compatibility
    WorkflowInput,
    WorkflowResult
)

from flow.temporal.workflows.step_workflow import (
    StepWorkflow,
    SimpleStepWorkflow,
    StepInput,
    StepResult,
    StepStatus
)

from flow.temporal.workflows.group_workflow import (
    GroupWorkflow,
    SimpleGroupWorkflow,
    GroupInput,
    GroupResult,
    GroupExecutionMode as GroupMode,
    StepDefinition as GroupStepDefinition
)

from flow.temporal.workflows.document_processing_workflow import (
    DocumentProcessingWorkflow,
    DocumentProcessingInput,
    DocumentProcessingResult
)

__all__ = [
    # Main workflows
    "ConductorWorkflow",
    "StepWorkflow",
    "GroupWorkflow",
    "SimpleStepWorkflow",
    "SimpleGroupWorkflow",
    "DocumentProcessingWorkflow",
    
    # Input/Output models
    "ConductorInput",
    "ConductorResult",
    "StepInput",
    "StepResult",
    "GroupInput",
    "GroupResult",
    "DocumentProcessingInput",
    "DocumentProcessingResult",
    
    # Definition models
    "StepDefinition",
    "StepGroup",
    "WorkflowDefinition",
    "GroupStepDefinition",
    
    # Enums
    "StepStatus",
    "GroupExecutionMode",
    "GroupMode",
    
    # Legacy (deprecated)
    "WorkflowInput",
    "WorkflowResult"
]