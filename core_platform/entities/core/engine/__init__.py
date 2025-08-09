"""
Workflow Engine Entities

Core entities for the workflow execution engine.
Organized for clarity and modularity.
"""

from .workflow_template import WorkflowTemplate
from .workflow_definition import WorkflowDefinition  
from .workflow_run import WorkflowRun, StepRun

__all__ = [
    # Template (Blueprint)
    "WorkflowTemplate",
    
    # Definition (Concrete Instance)
    "WorkflowDefinition",
    
    # Execution (Runtime)
    "WorkflowRun",
    "StepRun",
]