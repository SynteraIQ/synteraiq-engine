"""
CapEx Domain Schemas

Pydantic schemas for CapEx domain
"""

from .approval import *
from .capex import *

__all__ = [
    # From capex
    "CapExProposalBase",
    "CapExProposalCreate",
    "CapExProposalResponse",
    "AOPProjectBase",
    "AOPProjectCreate",
    "AOPProjectResponse"  # From approval
    "ApprovalBase",
    "ApprovalCreate",
    "ApprovalResponse",
]
