"""
CapEx approval workflow definitions.
"""
from flow.flows.finance.capex.proposal_workflow import (
    get_capex_proposal_workflow,
    get_capex_resubmission_workflow
)
from flow.flows.finance.capex.approval_levels import (
    get_approval_levels,
    determine_approval_path
)

__all__ = [
    "get_capex_proposal_workflow",
    "get_capex_resubmission_workflow",
    "get_approval_levels",
    "determine_approval_path"
]