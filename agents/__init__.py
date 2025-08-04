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

# Re-export common agents for backward compatibility
from .common import (
    CostEstimatorAgent,
    ROIEstimatorAgent,
    DescriptionAgent,
    JustificationAgent,
    ProposalNumberAgent,
    AutofillAgent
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