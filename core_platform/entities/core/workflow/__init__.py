"""
Workflow Entities - MVP Version

Simplified workflow entities for MVP:
- Definition: Workflow configuration
- Run: Workflow execution tracking  
- StepRun: Individual step execution
"""

from .workflow_definition import WorkflowDefinition  
from .workflow_run import WorkflowRun, StepRun

__all__ = [
    # Definition (Workflow Configuration)
    "WorkflowDefinition",
    
    # Execution (Runtime)
    "WorkflowRun",
    "StepRun",
]