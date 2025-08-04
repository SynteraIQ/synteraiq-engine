"""
Agent Registry - Register all available agents
"""

from agents.core import get_orchestrator
from agents.common import (
    CostEstimatorAgent,
    ROIEstimatorAgent,
    DescriptionAgent,
    JustificationAgent,
    ProposalNumberAgent,
    AutofillAgent
)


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