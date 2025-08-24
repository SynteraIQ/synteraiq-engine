"""
Workflow entities module.

Generic workflow engine entities that can be used across different business domains.
"""

from .workflow_definition import WorkflowDefinition
from .workflow_instance import WorkflowInstance

__all__ = [
    "WorkflowDefinition",
    "WorkflowInstance",
]