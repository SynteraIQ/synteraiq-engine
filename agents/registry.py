"""
Agent Registry - Register all available agents
"""

from agents.framework import get_orchestrator

from .common import AutofillAgent, CostEstimatorAgent
from .common import DescriptionSuggesterAgent as DescriptionAgent
from .common import JustificationSuggesterAgent as JustificationAgent
from .common import ProposalNumberSuggesterAgent as ProposalNumberAgent
from .common import ROIEstimatorAgent


def register_all_agents():
    """Register all available agents with the orchestrator"""
    orchestrator = get_orchestrator()

    # Register all agents
    orchestrator.register_agent(CostEstimatorAgent())
    orchestrator.register_agent(ROIEstimatorAgent())
    orchestrator.register_agent(DescriptionAgent())
    orchestrator.register_agent(JustificationAgent())
    orchestrator.register_agent(ProposalNumberAgent())
    orchestrator.register_agent(AutofillAgent())

    return orchestrator
