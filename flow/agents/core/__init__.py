"""
Core Workflow Agents

Built-in agents available to all workflows.
"""

from .start_agent import StartAgent
from .approval_agent import ApprovalAgent

__all__ = [
    "StartAgent",
    "ApprovalAgent",
]
