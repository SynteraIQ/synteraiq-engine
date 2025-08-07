"""
Finance Schemas

Pydantic models for finance domain.
"""

from .aop_project_schema import (
    AOPProjectCreate,
    AOPProjectUpdate,
    AOPProjectResponse,
    AOPProjectYearCreate,
    AOPProjectYearUpdate,
    AOPProjectYearResponse,
    AOPProjectWithYearsCreate,
    AOPProjectWithYearsUpdate
)

from .capex_proposal_schema import (
    CapExProposalCreate,
    CapExProposalUpdate,
    CapExProposalResponse,
    CapExProposalSubmit,
    CapExProposalApprove,
    CapExProposalReject,
    CapExProposalFilter,
    CapExProposalListResponse
)

__all__ = [
    # AOP Project
    "AOPProjectCreate",
    "AOPProjectUpdate",
    "AOPProjectResponse",
    "AOPProjectYearCreate",
    "AOPProjectYearUpdate",
    "AOPProjectYearResponse",
    "AOPProjectWithYearsCreate",
    "AOPProjectWithYearsUpdate",
    # CapEx Proposal
    "CapExProposalCreate",
    "CapExProposalUpdate",
    "CapExProposalResponse",
    "CapExProposalSubmit",
    "CapExProposalApprove",
    "CapExProposalReject",
    "CapExProposalFilter",
    "CapExProposalListResponse"
]