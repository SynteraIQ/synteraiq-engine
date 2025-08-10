"""
Core Platform Schemas

API request/response schemas organized by domain.
"""

# Import all schemas from submodules
from .finance.capex import *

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