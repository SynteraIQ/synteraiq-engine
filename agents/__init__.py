"""
SynteraIQ Agents

AI agents for task-specific processing and tool usage.
"""

# Re-export agents for backward compatibility
from .common import AutofillAgent, CostEstimatorAgent
from .common import DescriptionSuggesterAgent as DescriptionAgent
from .common import JustificationSuggesterAgent as JustificationAgent
from .common import ProposalNumberSuggesterAgent as ProposalNumberAgent
from .common import ROIEstimatorAgent
from .framework import (
    AgentOrchestrator,
    AgentRequest,
    AgentResponse,
    AgentType,
    BaseAgent,
    get_orchestrator,
    initialize_agents,
)
from .registry import register_all_agents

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
    "AutofillAgent",
]
