"""
Agent Registry - Register all available agents
"""

from agents.core import get_orchestrator
from agents.finance.common import (
    CostEstimatorAgent,
    ROIEstimatorAgent,
    AutoFillAgent,
    DescriptionSuggesterAgent,
    JustificationSuggesterAgent,
    ProposalIdSuggesterAgent
)


def register_all_agents():
    """Register all available agents with the orchestrator"""
    orchestrator = get_orchestrator()
    
    # Register all agents
    orchestrator.register_agent(CostEstimatorAgent())
    orchestrator.register_agent(ROIEstimatorAgent())
    orchestrator.register_agent(DescriptionSuggesterAgent())
    orchestrator.register_agent(JustificationSuggesterAgent())
    orchestrator.register_agent(ProposalIdSuggesterAgent())
    orchestrator.register_agent(AutoFillAgent())
    
    return orchestrator