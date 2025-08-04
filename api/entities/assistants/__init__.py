"""
Assistant Entities

Database models for assistant-specific functionality
"""

from .approval import (
    Approval,
    ApprovalAudit,
    ApprovalComment,
    ApprovalStatus,
    ApprovalTemplate,
)
from .approval_workflow import ApprovalRequest, ApprovalWorkflow
from .capex import AOPProject, CapExApproval, CapExProposal

__all__ = [
    "AOPProject",
    "CapExProposal",
    "CapExApproval",
    "ApprovalWorkflow",
    "ApprovalRequest",
    "Approval",
    "ApprovalStatus",
    "ApprovalComment",
    "ApprovalTemplate",
    "ApprovalAudit",
]
