"""
CapEx Schemas

Request/Response schemas for CapEx and AOP operations.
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
    CapExProposalListItem,
    CapExProposalListResponse,
    CapExProposalDashboardMetrics
)

from .aop_upload_schema import (
    AOPUploadResponse,
    AOPDashboardMetrics,
    DepartmentMetrics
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
    "CapExProposalListItem",
    "CapExProposalListResponse",
    "CapExProposalDashboardMetrics",
    # AOP Upload
    "AOPUploadResponse",
    "AOPDashboardMetrics",
    "DepartmentMetrics",
]