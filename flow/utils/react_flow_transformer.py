"""
React Flow Transformer - Compatibility Wrapper

This module provides backward compatibility for the old import path.
The actual implementation has been moved to flow.builder.transformer.

This wrapper maintains the legacy API while using the new modular architecture.
"""

from typing import Dict, Any, Optional
from uuid import UUID

from flow.builder.transformer.orchestrator import TransformationOrchestrator
from flow.core.models import WorkflowDefinition


class ReactFlowTransformer:
    """
    Legacy transformer class for backward compatibility.
    
    Wraps the new TransformationOrchestrator to maintain the old API.
    
    Usage:
        transformer = ReactFlowTransformer()
        workflow_def = transformer.transform(react_flow_json)
    """
    
    def __init__(self):
        self.orchestrator = TransformationOrchestrator()
    
    def transform(
        self,
        json_data: Dict[str, Any],
        workflow_id: Optional[UUID] = None,
        workflow_name: Optional[str] = None,
        validate: bool = True
    ) -> WorkflowDefinition:
        """
        Transform React Flow JSON to workflow definition.
        
        Args:
            json_data: Raw React Flow JSON from frontend
            workflow_id: Optional workflow ID
            workflow_name: Optional workflow name
            validate: Whether to validate the result
            
        Returns:
            WorkflowDefinition: Transformed and validated workflow
            
        Raises:
            ValueError: If transformation fails
        """
        result = self.orchestrator.transform(
            json_data=json_data,
            workflow_id=workflow_id,
            workflow_name=workflow_name,
            validate=validate
        )
        
        if not result.success:
            error_messages = [str(error) for error in result.errors]
            raise ValueError(f"React Flow transformation failed: {'; '.join(error_messages)}")
        
        return result.workflow


def transform_react_flow(
    json_data: Dict[str, Any],
    workflow_name: Optional[str] = None,
    workflow_id: Optional[UUID] = None
) -> WorkflowDefinition:
    """
    Convenience function to transform React Flow JSON.
    
    This is a simpler interface for one-off transformations.
    
    Args:
        json_data: Raw React Flow JSON from frontend
        workflow_name: Optional workflow name
        workflow_id: Optional workflow ID
        
    Returns:
        WorkflowDefinition: Transformed and validated workflow
        
    Raises:
        ValueError: If transformation fails
        
    Example:
        workflow = transform_react_flow(react_flow_json, workflow_name="My Workflow")
    """
    transformer = ReactFlowTransformer()
    return transformer.transform(
        json_data=json_data,
        workflow_id=workflow_id,
        workflow_name=workflow_name
    )


__all__ = [
    "ReactFlowTransformer",
    "transform_react_flow"
]

