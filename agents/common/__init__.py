"""
Common Agents - Reusable agents across domains

These agents provide functionality that's useful across multiple domains
like CapEx, OpEx, HR, etc.
"""

from .autofill_agent import AutofillAgent
from .cost_estimator import CostEstimatorAgent
from .description_suggester import DescriptionSuggesterAgent
from .justification_suggester import JustificationSuggesterAgent
from .proposal_number_suggester import ProposalNumberSuggesterAgent
from .roi_estimator import ROIEstimatorAgent

__all__ = [
    "CostEstimatorAgent",
    "ROIEstimatorAgent",
    "AutofillAgent",
    "DescriptionSuggesterAgent",
    "JustificationSuggesterAgent",
    "ProposalNumberSuggesterAgent",
]
