"""
CapEx entities module.
"""

from .aop_project import AOPProject, AOPProjectYear
from .aop_project_year_view import AOPProjectYearView
from .aop_upload_history import AOPUploadHistory
from .capex_proposal import CapExProposal
from .capex_attachment import CapExAttachment
from .capex_approval_history import CapExApprovalHistory
from .approval_threshold import ApprovalThreshold  # DEPRECATED - use ApprovalMatrix instead
from .approval_matrix import ApprovalMatrix, ApprovalLevel, ApprovalConditions
from .budget_movement import CapExBudgetMovement
from .cross_utilization_allocation import CrossUtilizationAllocation
from .cross_utilization_request import CrossUtilizationRequest

__all__ = [
    "AOPProject",
    "AOPProjectYear",
    "AOPProjectYearView",  # NEW: View with computed budget fields
    "AOPUploadHistory",
    "CapExProposal",
    "CapExAttachment",
    "CapExApprovalHistory",
    "ApprovalThreshold",  # DEPRECATED - kept for DB migrations/audit only
    "ApprovalMatrix",
    "ApprovalLevel",
    "ApprovalConditions",
    "CapExBudgetMovement",
    "CrossUtilizationAllocation",
    "CrossUtilizationRequest",
]
