"""
Agent module initialization.

Imports all agents to register them with the global registry.
"""
from flow.agents.base import (
    BaseStepAgent,
    CompositeAgent,
    StepConfig,
    StepResult,
    StepStatus,
    ExecutionContext
)

# Import all agents to trigger registration
from flow.agents.approval import ApprovalAgent
from flow.agents.notification import NotificationAgent
from flow.agents.transform import TransformAgent, ValidationAgent
from flow.agents.llm import LLMExtractionAgent, DecisionAgent

# Try to import enhanced approval if available
try:
    from flow.agents.approval_enhanced import EnhancedApprovalAgent
except ImportError:
    EnhancedApprovalAgent = None

# Export commonly used classes
__all__ = [
    # Base classes
    "BaseStepAgent",
    "CompositeAgent",
    "StepConfig",
    "StepResult",
    "StepStatus",
    "ExecutionContext",
    # Concrete agents
    "ApprovalAgent",
    "NotificationAgent",
    "TransformAgent",
    "ValidationAgent",
    "LLMExtractionAgent",
    "DecisionAgent"
]

if EnhancedApprovalAgent:
    __all__.append("EnhancedApprovalAgent")