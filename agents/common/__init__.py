"""
Common Agents

Shared agents across all domains
"""

from .autofill_agent import AutoFillAgent
from .cost_estimator import CostEstimatorAgent
from .roi_estimator import ROIEstimatorAgent
from .description_suggester import DescriptionSuggesterAgent
from .justification_suggester import JustificationSuggesterAgent
from .proposal_id_suggester import ProposalIdSuggesterAgent

__all__ = [
    "AutoFillAgent",
    "CostEstimatorAgent",
    "ROIEstimatorAgent",
    "DescriptionSuggesterAgent",
    "JustificationSuggesterAgent",
    "ProposalIdSuggesterAgent"
]