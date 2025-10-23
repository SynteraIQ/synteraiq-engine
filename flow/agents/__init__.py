"""
Workflow Agent System

Dynamic agent resolution and execution.
"""

from .base_agent import BaseAgent, AgentNotFoundError, AgentExecutionError
from .registry import AgentRegistry, AgentInfo, agent_registry

# Import and register core agents
from .core.start_agent import StartAgent
from .core.end_agent import EndAgent
from .core.approval_agent import ApprovalAgent

# Register core agents on import


__all__ = [
    "BaseAgent",
    "AgentNotFoundError",
    "AgentExecutionError",
    "AgentRegistry",
    "AgentInfo",
    "agent_registry",
    "StartAgent",
    "EndAgent",
    "ApprovalAgent",
]
