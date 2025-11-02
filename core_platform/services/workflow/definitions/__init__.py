"""
Workflow Management Services

Services for managing workflow definitions and visual workflows.
"""

from .definition_service import WorkflowDefinitionService
from .react_flow_workflow_service import ReactFlowWorkflowService

__all__ = [
    "WorkflowDefinitionService",  # Generic CRUD + lifecycle (consolidated from AuthoringService)
    "ReactFlowWorkflowService",   # Visual workflow builder (React Flow)
]
