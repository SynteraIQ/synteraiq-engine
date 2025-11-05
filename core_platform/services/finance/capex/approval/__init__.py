"""
Approval Services

- ApprovalQueryService: Read-only queries for approval UX (orchestrates proposal + workflow)
- ApprovalOrchestrationService: Orchestrates approval actions (RBAC + signal sending, NO DB updates)
- ApprovalMatrixService: Approval matrix configuration (business rules)

ARCHITECTURE:
- Queries: ApprovalQueryService (read-only, batch fetching)
- Actions: ApprovalOrchestrationService (RBAC, validation, signal sending)
- Config: ApprovalMatrixService (business rules)

Database updates happen via Temporal activities, not services!
"""

from .approval_query_service import ApprovalQueryService
from .approval_orchestration_service import ApprovalOrchestrationService
from .approval_matrix_service import ApprovalMatrixService

__all__ = [
    "ApprovalQueryService",
    "ApprovalOrchestrationService",
    "ApprovalMatrixService",
]

