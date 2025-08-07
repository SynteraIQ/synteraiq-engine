"""
CapEx approval workflow definitions.
"""
from flow.flows.capex.proposal_workflow import (
    get_capex_proposal_workflow,
    get_capex_resubmission_workflow
)
from flow.flows.capex.approval_levels import (
    get_approval_levels,
    determine_approval_path
)

__all__ = [
    "get_capex_proposal_workflow",
    "get_capex_resubmission_workflow",
    "get_approval_levels",
    "determine_approval_path"
]