"""
Base Agent Router
Provides common agent functionality and registry management
"""

import logging
from datetime import datetime
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from agents.framework import AgentType, get_orchestrator, initialize_agents
from api.entities.core.user import User
from api.framework.middleware.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/agents", tags=["Agents"])


@router.get("/")
async def list_agents(
    agent_type: AgentType = None, current_user: User = Depends(get_current_user)
):
    """List all available agents"""
    orchestrator = get_orchestrator()
    agents = []

    for agent_name, agent in orchestrator._agents.items():
        agent_info = {
            "name": agent_name,
            "type": (
                agent.agent_type.value
                if hasattr(agent.agent_type, "value")
                else str(agent.agent_type)
            ),
            "description": agent.__class__.__name__,
        }
        agents.append(agent_info)

    if agent_type:
        agents = [a for a in agents if a["type"] == agent_type]

    return {"agents": agents, "total": len(agents)}


@router.get("/types")
async def get_agent_types(current_user: User = Depends(get_current_user)):
    """Get available agent types"""
    return {
        "types": [
            {
                "name": "AUTOFILL",
                "description": "Automatically fill forms from context",
            },
            {"name": "COST_EXTRACTOR", "description": "Extract cost information"},
            {"name": "ROI_CALCULATOR", "description": "Calculate return on investment"},
            {
                "name": "PROPOSAL_GENERATOR",
                "description": "Generate complete proposals",
            },
            {"name": "DOCUMENT_ANALYZER", "description": "Analyze document content"},
            {"name": "CUSTOM", "description": "Custom agent implementation"},
        ]
    }


@router.get("/{agent_name}")
async def get_agent_details(
    agent_name: str, current_user: User = Depends(get_current_user)
):
    """Get detailed information about a specific agent"""
    orchestrator = get_orchestrator()

    if agent_name not in orchestrator._agents:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    agent = orchestrator._agents[agent_name]
    return {
        "name": agent_name,
        "type": (
            agent.agent_type.value
            if hasattr(agent.agent_type, "value")
            else str(agent.agent_type)
        ),
        "class": agent.__class__.__name__,
        "module": agent.__class__.__module__,
    }


@router.get("/{agent_name}/metrics")
async def get_agent_metrics(
    agent_name: str,
    time_range: str = "24h",
    current_user: User = Depends(get_current_user),
):
    """Get performance metrics for an agent"""
    # TODO: Fetch actual metrics from monitoring system
    return {
        "agent_name": agent_name,
        "time_range": time_range,
        "metrics": {
            "execution_count": 1523,
            "success_rate": 95.7,
            "average_latency_ms": 234.5,
            "error_rate": 4.3,
            "last_execution": datetime.now(),
        },
        "performance_trend": {
            "latency": "stable",
            "error_rate": "decreasing",
            "throughput": "increasing",
        },
    }


@router.get("/health")
async def health_check():
    """Check if agent service is healthy"""
    orchestrator = get_orchestrator()
    agent_count = len(orchestrator._agents)

    return {
        "status": "healthy",
        "service": "agents",
        "agent_count": agent_count,
        "timestamp": datetime.now(),
    }
