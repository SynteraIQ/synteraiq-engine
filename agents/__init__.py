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
    AgentCapability,
    AgentOrchestrator,
    AgentRequest,
    AgentResponse,
    AgentType,
    BaseAgent,
    Priority,
    get_orchestrator,
    initialize_agents,
)
from .registry import (
    register,
    resolve,
    get_agent,
    list_agents,
    list_agents_by_type,
    is_registered,
    get_agent_info,
    register_all_agents,
)

__all__ = [
    # Base classes
    "BaseAgent",
    "AgentOrchestrator",
    "AgentType",
    "AgentRequest",
    "AgentResponse",
    "AgentCapability",
    "Priority",
    # Orchestration
    "get_orchestrator",
    "initialize_agents",
    # Registry
    "register",
    "resolve",
    "get_agent",
    "list_agents",
    "list_agents_by_type",
    "is_registered",
    "get_agent_info",
    "register_all_agents",
    # Legacy agent exports
    "CostEstimatorAgent",
    "ROIEstimatorAgent",
    "DescriptionAgent",
    "JustificationAgent",
    "ProposalNumberAgent",
    "AutofillAgent",
]
