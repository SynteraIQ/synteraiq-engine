"""
Assistant Entities

Database models for assistant-specific functionality
"""

# from .approval import (  # Deprecated - use core.workflow instead
#     Approval,
#     ApprovalAudit,
#     ApprovalComment,
#     ApprovalStatus,
#     ApprovalTemplate,
# )
# from .approval_workflow import ApprovalRequest, ApprovalWorkflow  # Deprecated - use core.workflow instead
from .capex import AOPProject, CapExApproval, CapExProposal, ApprovalStatus

__all__ = [
    "AOPProject",
    "CapExProposal",
    "CapExApproval",
    # "ApprovalWorkflow",  # Deprecated - use core.workflow
    # "ApprovalRequest",   # Deprecated - use core.workflow
    # "Approval",  # Deprecated - use core.workflow
    "ApprovalStatus",  # From capex.py
    # "ApprovalComment",  # Deprecated - use core.workflow
    # "ApprovalTemplate",  # Deprecated - use core.workflow
    # "ApprovalAudit",  # Deprecated - use core.workflow
]
