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

# Re-export agents for backward compatibility
from .cost_estimator import CostEstimatorAgent
from .roi_estimator import ROIEstimatorAgent
from .autofill_agent import AutoFillAgent as AutofillAgent
from .description_suggester import DescriptionSuggesterAgent as DescriptionAgent
from .justification_suggester import JustificationSuggesterAgent as JustificationAgent
from .proposal_number_suggester import ProposalNumberSuggesterAgent as ProposalNumberAgent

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