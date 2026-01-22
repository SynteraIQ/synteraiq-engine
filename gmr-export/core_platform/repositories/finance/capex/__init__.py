"""
CapEx Repositories

Organized into logical modules:
- aop/: Annual Operating Plan repositories
- proposal/: Proposal and attachment repositories
- approval/: Approval matrix repository
- budget/: Cross-utilization repositories
"""

# AOP Repositories
from .aop import (
    AOPProjectRepository,
    AOPProjectYearRepository,
    AOPUploadHistoryRepository,
)

# Proposal Repositories
from .proposal import (
    CapExProposalRepository,
    AttachmentRepository,
)

# Approval Repositories
from .approval import (
    ApprovalMatrixRepository,
)

# Budget Repositories
from .budget import (
    CrossUtilizationRequestRepository,
    CrossUtilizationAllocationRepository,
    CapExBudgetMovementRepository,
)

__all__ = [
    # AOP
    "AOPProjectRepository",
    "AOPProjectYearRepository",
    "AOPUploadHistoryRepository",

    # Proposal
    "CapExProposalRepository",
    "AttachmentRepository",

    # Approval
    "ApprovalMatrixRepository",

    # Budget
    "CrossUtilizationRequestRepository",
    "CrossUtilizationAllocationRepository",
    "CapExBudgetMovementRepository",
]
