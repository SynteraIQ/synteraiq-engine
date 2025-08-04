"""
Common Agents - Shared across all domains (CapEx, OpEx, etc.)
"""

from .cost_estimator import CostEstimatorAgent
from .roi_estimator import ROIEstimatorAgent
from .description_generator import DescriptionAgent
from .justification_writer import JustificationAgent
from .proposal_number_generator import ProposalNumberAgent
from .autofill_agent import AutofillAgent

__all__ = [
    'CostEstimatorAgent',
    'ROIEstimatorAgent',
    'DescriptionAgent',
    'JustificationAgent',
    'ProposalNumberAgent',
    'AutofillAgent'
]