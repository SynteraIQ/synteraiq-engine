"""
Agent Routers Module
Top-level agent functionality
"""

from .agent_router import router as agent_router
from .base_agent_router import router as base_agent_router
from .capex_agent_router import router as capex_agent_router

__all__ = [
    "agent_router",  # Main unified router
    "base_agent_router",  # Legacy
    "capex_agent_router"  # Legacy
]
