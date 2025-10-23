"""
Agent Registry Router

API endpoints for agent registry - discovering and managing workflow agents.

Features:
- List all agents
- Filter agents by type/domain
- Get agent details with schemas
- Search agents
- Agent statistics
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow.registry.agent_registry_service import (
    AgentRegistryService,
    AgentNotFoundException
)

router = APIRouter(
    prefix="/agents",
    tags=["Agent Registry"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# List All Agents
# ============================================================================
@router.get(
    "",
    summary="List all agents",
    description="Get list of all available workflow agents",
    response_model=Dict[str, Any]
)
async def list_agents(
    agent_type: Optional[str] = Query(None, description="Filter by type: 'core', 'domain', 'custom'"),
    domain: Optional[str] = Query(None, description="Filter by domain (e.g., 'finance', 'hr')"),
    include_inactive: bool = Query(False, description="Include inactive agents"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List all available workflow agents.
    
    Agents are categorized as:
    - **Core**: Built-in agents available to all workflows (e.g., approval, notification)
    - **Domain**: Domain-specific agents (e.g., budget_check for finance)
    - **Custom**: Workspace-specific custom agents
    
    Can be filtered by:
    - Agent type
    - Domain
    - Active status
    
    Example Response:
    {
        "success": true,
        "data": {
            "agents": [
                {
                    "agent_id": "approval_agent",
                    "name": "Approval Agent",
                    "description": "Handles approval requests",
                    "agent_type": "core",
                    "domain": null,
                    "input_schema": {...},
                    "output_schema": {...},
                    "version": "1.0.0"
                },
                {
                    "agent_id": "budget_check_agent",
                    "name": "Budget Check",
                    "agent_type": "domain",
                    "domain": "finance",
                    "input_schema": {...},
                    "output_schema": {...}
                }
            ],
            "total": 2,
            "filters": {
                "agent_type": null,
                "domain": null
            }
        }
    }
    """
    try:
        service = AgentRegistryService(session)
        
        # For custom agents, include workspace filter
        workspace_id = current_user.workspace_id if agent_type == "custom" else None
        
        agents = await service.list_agents(
            agent_type=agent_type,
            domain=domain,
            workspace_id=workspace_id,
            include_inactive=include_inactive
        )
        
        return {
            "success": True,
            "message": f"Retrieved {len(agents)} agents",
            "data": {
                "agents": agents,
                "total": len(agents),
                "filters": {
                    "agent_type": agent_type,
                    "domain": domain,
                    "include_inactive": include_inactive
                }
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to list agents: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Agent Details
# ============================================================================
@router.get(
    "/{agent_id}",
    summary="Get agent details",
    description="Get detailed information about a specific agent",
    response_model=Dict[str, Any]
)
async def get_agent(
    agent_id: str = Path(..., description="Agent ID (e.g., 'approval_agent')"),
    version: Optional[str] = Query(None, description="Specific version (defaults to latest)"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get detailed information about an agent.
    
    Includes:
    - Agent metadata
    - Input schema (what the agent needs)
    - Output schema (what the agent returns)
    - Configuration schema
    - Handler information
    
    Example Response:
    {
        "success": true,
        "data": {
            "agent_id": "budget_check_agent",
            "name": "Budget Check",
            "description": "Check if budget is available",
            "agent_type": "domain",
            "domain": "finance",
            "input_schema": {
                "type": "object",
                "required": ["amount", "department_id"],
                "properties": {
                    "amount": {"type": "number", "minimum": 0},
                    "department_id": {"type": "string", "format": "uuid"},
                    "budget_period": {"type": "string"}
                }
            },
            "output_schema": {
                "type": "object",
                "properties": {
                    "available": {"type": "boolean"},
                    "current_budget": {"type": "number"},
                    "utilized": {"type": "number"},
                    "remaining": {"type": "number"}
                }
            },
            "config_schema": {...},
            "handler_class": "agents.finance.BudgetCheckAgent",
            "version": "1.0.0"
        }
    }
    """
    try:
        service = AgentRegistryService(session)
        agent = await service.get_agent(
            agent_id=agent_id,
            workspace_id=current_user.workspace_id,
            version=version
        )
        
        return {
            "success": True,
            "message": f"Retrieved agent '{agent_id}'",
            "data": agent
        }
        
    except AgentNotFoundException as e:
        return {
            "success": False,
            "message": str(e),
            "errors": [str(e)],
            "data": None
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get agent: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Agents by Domain
# ============================================================================
@router.get(
    "/by-domain/{domain}",
    summary="Get agents for domain",
    description="Get all agents available for a specific domain",
    response_model=Dict[str, Any]
)
async def get_agents_by_domain(
    domain: str = Path(..., description="Domain ID (e.g., 'finance', 'hr')"),
    include_core: bool = Query(True, description="Include core agents"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get all agents available for a specific domain.
    
    Returns:
    - Core agents (if include_core=True)
    - Domain-specific agents for this domain
    
    This is useful when building workflows for a specific domain,
    as it shows all agents that can be used.
    
    Example Response:
    {
        "success": true,
        "data": {
            "domain": "finance",
            "agents": [
                {
                    "agent_id": "approval_agent",
                    "name": "Approval Agent",
                    "agent_type": "core"
                },
                {
                    "agent_id": "budget_check_agent",
                    "name": "Budget Check",
                    "agent_type": "domain",
                    "domain": "finance"
                },
                {
                    "agent_id": "roi_calculator_agent",
                    "name": "ROI Calculator",
                    "agent_type": "domain",
                    "domain": "finance"
                }
            ],
            "total": 3,
            "core_count": 1,
            "domain_count": 2
        }
    }
    """
    try:
        service = AgentRegistryService(session)
        agents = await service.get_agents_by_domain(
            domain=domain,
            include_core=include_core
        )
        
        # Count by type
        core_count = sum(1 for a in agents if a['agent_type'] == 'core')
        domain_count = sum(1 for a in agents if a['agent_type'] == 'domain')
        
        return {
            "success": True,
            "message": f"Retrieved {len(agents)} agents for domain '{domain}'",
            "data": {
                "domain": domain,
                "agents": agents,
                "total": len(agents),
                "core_count": core_count,
                "domain_count": domain_count
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get agents for domain: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Search Agents
# ============================================================================
@router.get(
    "/search",
    summary="Search agents",
    description="Search agents by name or description",
    response_model=Dict[str, Any]
)
async def search_agents(
    query: str = Query(..., min_length=1, description="Search query"),
    agent_type: Optional[str] = Query(None, description="Filter by type"),
    domain: Optional[str] = Query(None, description="Filter by domain"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search agents by name, description, or agent_id.
    
    Example Response:
    {
        "success": true,
        "data": {
            "query": "approval",
            "results": [
                {
                    "agent_id": "approval_agent",
                    "name": "Approval Agent",
                    "description": "Handles approval requests",
                    "agent_type": "core",
                    "input_schema": {...},
                    "output_schema": {...}
                }
            ],
            "total": 1
        }
    }
    """
    try:
        service = AgentRegistryService(session)
        results = await service.search_agents(
            query=query,
            agent_type=agent_type,
            domain=domain,
            limit=limit
        )
        
        return {
            "success": True,
            "message": f"Found {len(results)} matching agents",
            "data": {
                "query": query,
                "results": results,
                "total": len(results),
                "filters": {
                    "agent_type": agent_type,
                    "domain": domain
                }
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to search agents: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Agent Statistics
# ============================================================================
@router.get(
    "/statistics",
    summary="Get agent statistics",
    description="Get statistics about the agent registry",
    response_model=Dict[str, Any]
)
async def get_agent_statistics(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get statistics about the agent registry.
    
    Example Response:
    {
        "success": true,
        "data": {
            "total_agents": 25,
            "core_agents": 8,
            "domain_agents": 15,
            "custom_agents": 2,
            "agents_by_domain": {
                "finance": 4,
                "hr": 3,
                "procurement": 3,
                "legal": 3,
                "operations": 2
            }
        }
    }
    """
    try:
        service = AgentRegistryService(session)
        stats = await service.get_agent_statistics()
        
        return {
            "success": True,
            "message": "Retrieved agent statistics",
            "data": stats
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get statistics: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Agent Types
# ============================================================================
@router.get(
    "/types",
    summary="Get agent types",
    description="Get list of agent type categories",
    response_model=Dict[str, Any]
)
async def get_agent_types(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get list of agent type categories.
    
    Useful for filtering UI.
    
    Example Response:
    {
        "success": true,
        "data": {
            "agent_types": [
                {"value": "core", "label": "Core Agents"},
                {"value": "domain", "label": "Domain Agents"},
                {"value": "custom", "label": "Custom Agents"}
            ]
        }
    }
    """
    try:
        service = AgentRegistryService(session)
        types = await service.get_agent_types()
        
        return {
            "success": True,
            "message": "Retrieved agent types",
            "data": {
                "agent_types": types
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get agent types: {str(e)}",
            "errors": [str(e)],
            "data": None
        }

