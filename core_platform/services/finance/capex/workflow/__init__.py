"""
CapEx Workflow Services

Resolution and Submission of workflows for CapEx proposals.
"""

from .capex_workflow_resolution_service import CapExWorkflowResolutionService
from .workflow_submission_service import WorkflowSubmissionService

__all__ = [
    "CapExWorkflowResolutionService",  # Decides which workflow to use
    "WorkflowSubmissionService",        # Executes workflow submission
]

