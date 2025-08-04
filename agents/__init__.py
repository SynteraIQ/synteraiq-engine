"""
SynteraIQ Agents

AI agents for task-specific processing and tool usage.
"""

from .core import (
    BaseAgent,
    AgentOrchestrator,
    AgentType,
    AgentRequest,
    AgentResponse,
    get_orchestrator,
    initialize_agents
)
from .registry import register_all_agents

# Re-export finance agents for backward compatibility
from .finance.common import (
    CostEstimatorAgent,
    ROIEstimatorAgent,
    AutoFillAgent as AutofillAgent,
    DescriptionSuggesterAgent as DescriptionAgent,
    JustificationSuggesterAgent as JustificationAgent,
    ProposalIdSuggesterAgent as ProposalNumberAgent
)

__all__ = [
    "BaseAgent",
    "AgentOrchestrator", 
    "AgentType",
    "AgentRequest",
    "AgentResponse",
    "get_orchestrator",
    "initialize_agents",
    "register_all_agents",
    "CostEstimatorAgent",
    "ROIEstimatorAgent",
    "DescriptionAgent",
    "JustificationAgent",
    "ProposalNumberAgent",
    "AutofillAgent"
]