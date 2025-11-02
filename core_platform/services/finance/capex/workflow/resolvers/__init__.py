"""
CapEx Workflow Resolvers

Entity-specific resolvers for CapEx workflow operations.
"""

from .capex_workflow_resolver import CapExWorkflowResolver
from .capex_approver_resolver import CapExApproverResolver

__all__ = [
    'CapExWorkflowResolver',
    'CapExApproverResolver',
]
