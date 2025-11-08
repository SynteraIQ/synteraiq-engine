"""
CapEx Services Package

Organized into logical modules:
- aop/: Annual Operating Plan services
- proposal/: Proposal management services
- approval/: Approval and approval matrix services
- budget/: Budget and cross-utilization services
- workflow/: CapEx workflow resolution services
"""

# AOP Services
from .aop import (
    AOPProjectService,
    AOPDashboardService,
    AOPUploadService,
)

# Proposal Services
from .proposal import (
    CapExProposalService,
    CapExAutofillService,
    AttachmentService,
)

# Approval Services
from .approval import (
    ApprovalQueryService,
    ApprovalMatrixService,
)

# Budget Services
from .budget import (
    BudgetMutationService,
    BudgetQueryService,
    BudgetStatus,
    CrossUtilizationService,
)

# Workflow Services
from .workflow import (
    CapExWorkflowResolutionService,
    WorkflowSubmissionService,
)

__all__ = [
    # AOP
    "AOPProjectService",
    "AOPDashboardService",
    "AOPUploadService",

    # Proposal
    "CapExProposalService",
    "CapExAutofillService",
    "AttachmentService",

    # Approval
    "ApprovalQueryService",
    "ApprovalMatrixService",

    # Budget
    "BudgetMutationService",
    "BudgetQueryService",
    "BudgetStatus",
    "CrossUtilizationService",

    # Workflow
    "CapExWorkflowResolutionService",
    "WorkflowSubmissionService",
]
