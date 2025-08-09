"""
Workflow Entities

Core workflow domain entities organized by lifecycle:
- Template: Reusable workflow blueprints
- Definition: Concrete workflow instances
- Run: Workflow execution tracking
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