"""
Finance domain workflow definitions.

This module contains all finance-related business workflows including:
- CapEx (Capital Expenditure) approval workflows
- OpEx (Operational Expenditure) workflows (future)
- Procurement workflows (future)
- Budget approval workflows (future)
"""

# Re-export CapEx workflows for convenience
from flow.flows.finance.capex import *

__all__ = [
    # CapEx workflows
    "get_capex_proposal_workflow",
    "get_capex_resubmission_workflow", 
    "get_approval_levels",
    "determine_approval_path"
]