"""
Workflow Transformer Package

Type-safe transformation pipeline from React Flow to internal workflow format.

Components:
- React Flow Parser: Parse and validate React Flow JSON
- Workflow Builder: Transform to internal format
- Workflow Validator: Validate internal format
- Transformation Orchestrator: Coordinate pipeline

Usage:
    from flow.builder.transformer import TransformationOrchestrator
    
    orchestrator = TransformationOrchestrator()
    result = orchestrator.transform(json_data, workflow_name="My Workflow")
    
    if result.success:
        workflow = result.workflow
        # Use validated workflow
    else:
        # Handle errors
        for error in result.errors:
            print(error)
"""

from .orchestrator import TransformationOrchestrator, PipelineResult
from .react_flow import ReactFlowParser, ParseResult
from .internal import (
    WorkflowBuilder,
    WorkflowValidator,
    ValidationResult,
    ValidationIssue
)

__all__ = [
    # Main orchestrator
    "TransformationOrchestrator",
    "PipelineResult",
    
    # React Flow components
    "ReactFlowParser",
    "ParseResult",
    
    # Internal components
    "WorkflowBuilder",
    "WorkflowValidator",
    "ValidationResult",
    "ValidationIssue",
]

