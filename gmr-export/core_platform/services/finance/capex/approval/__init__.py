"""
Approval Services (CapEx Domain - QUERIES ONLY)

- ApprovalQueryService: Read-only queries for approval UX (orchestrates proposal + workflow)
- ApprovalMatrixService: Approval matrix configuration (business rules)

ARCHITECTURE:
- Queries: ApprovalQueryService (read-only, batch fetching, domain-specific enrichment)
- Config: ApprovalMatrixService (business rules for approval routing)

For approval ACTIONS (approve/reject/hold/release):
  Use generic workflow execution endpoints:
    POST /workflows/runs/{run_id}/steps/{step_id}/approve
    POST /workflows/runs/{run_id}/steps/{step_id}/reject

  These use WorkflowStepOrchestrationService (generic, Temporal-first)
"""

from .approval_query_service import ApprovalQueryService
from .approval_matrix_service import ApprovalMatrixService

__all__ = [
    "ApprovalQueryService",
    "ApprovalMatrixService",
]

