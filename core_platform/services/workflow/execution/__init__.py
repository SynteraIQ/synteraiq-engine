"""
Workflow Execution Services

Services for executing workflows, managing runs, and querying workflow state.

CQRS Pattern:
- WorkflowExecutionService: Commands (write operations)
- WorkflowQueryService: Queries (read operations)
"""

from .execution_service import WorkflowExecutionService
from .query_service import WorkflowQueryService

# Note: WorkflowSubmissionService is CapEx-specific and lives in:
# core_platform/services/finance/capex/workflow/workflow_submission_service.py

__all__ = [
    "WorkflowExecutionService",  # Commands: start, approve, reject, cancel
    "WorkflowQueryService",      # Queries: get, list, search
]