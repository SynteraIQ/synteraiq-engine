"""
CapEx Agents

Capital Expenditure specific agents (currently all agents are common)
"""

# Import all from common since CapEx uses all common finance agents
from ..common import (
    AutoFillAgent,
    CostEstimatorAgent,
    ROIEstimatorAgent,
    DescriptionSuggesterAgent,
    JustificationSuggesterAgent,
    ProposalIdSuggesterAgent
)

__all__ = [
    "AutoFillAgent",
    "CostEstimatorAgent",
    "ROIEstimatorAgent",
    "DescriptionSuggesterAgent",
    "JustificationSuggesterAgent",
    "ProposalIdSuggesterAgent"
]