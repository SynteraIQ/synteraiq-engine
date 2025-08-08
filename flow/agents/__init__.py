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

# Import approval strategies
from flow.agents.approval_strategy import ApprovalStrategy, ApprovalType
from flow.agents.auto_approval_agent import AutoApprovalAgent
from flow.agents.manual_approval_agent import ManualApprovalAgent

# Import all agents to trigger registration
from flow.agents.approval import ApprovalAgent
from flow.agents.approval_refactored import (
    ApprovalAgentV2,
    HybridApprovalAgent,
    ApprovalStrategyFactory
)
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
    # Approval strategies
    "ApprovalStrategy",
    "ApprovalType",
    "AutoApprovalAgent",
    "ManualApprovalAgent",
    "HybridApprovalAgent",
    "ApprovalStrategyFactory",
    # Concrete agents
    "ApprovalAgent",
    "ApprovalAgentV2",
    "NotificationAgent",
    "TransformAgent",
    "ValidationAgent",
    "LLMExtractionAgent",
    "DecisionAgent"
]

if EnhancedApprovalAgent:
    __all__.append("EnhancedApprovalAgent")