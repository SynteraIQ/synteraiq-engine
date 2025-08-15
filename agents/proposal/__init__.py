"""
Proposal domain agents for CapEx platform
"""

from .proposal_agent import ProposalAgent, ProposalData, ValidationResult, Alternative
from .templates import ProposalTemplates

__all__ = [
    "ProposalAgent",
    "ProposalData",
    "ValidationResult",
    "Alternative",
    "ProposalTemplates"
]