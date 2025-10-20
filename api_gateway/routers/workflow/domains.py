"""
Domain Registry Router

API endpoints for domain registry - discovering and managing business domains
and their associated entity types.

Features:
- List all domains
- Get domain details with entity types
- Get entity type details
- Search entity types
- Domain statistics
"""

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow.registry.domain_registry_service import (
    DomainRegistryService,
    DomainNotFoundException,
    EntityTypeNotFoundException
)

router = APIRouter(
    prefix="/domains",
    tags=["Domain Registry"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# List All Domains
# ============================================================================
@router.get(
    "",
    summary="List all domains",
    description="Get list of all available business domains",
    response_model=Dict[str, Any]
)
async def list_domains(
    include_inactive: bool = Query(False, description="Include inactive domains"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List all available business domains.
    
    Returns domains with counts of:
    - Entity types
    - Agents
    - Workflows
    - Active workflow runs
    
    Example Response:
    {
        "success": true,
        "data": {
            "domains": [
                {
                    "id": "finance",
                    "name": "Finance & Accounting",
                    "description": "Financial workflows...",
                    "icon": "💰",
                    "entity_type_count": 3,
                    "agent_count": 4,
                    "workflow_count": 12
                }
            ],
            "total": 5
        }
    }
    """
    try:
        service = DomainRegistryService(session)
        domains = await service.list_domains(include_inactive=include_inactive)
        
        return {
            "success": True,
            "message": f"Retrieved {len(domains)} domains",
            "data": {
                "domains": domains,
                "total": len(domains)
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to list domains: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Domain Details
# ============================================================================
@router.get(
    "/{domain_id}",
    summary="Get domain details",
    description="Get detailed information about a specific domain",
    response_model=Dict[str, Any]
)
async def get_domain(
    domain_id: str = Path(..., description="Domain ID (e.g., 'finance', 'hr')"),
    include_entity_types: bool = Query(True, description="Include entity types"),
    include_agents: bool = Query(False, description="Include agents"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get detailed information about a domain.
    
    Includes:
    - Domain metadata
    - Entity types (if requested)
    - Agents (if requested)
    - Statistics
    
    Example Response:
    {
        "success": true,
        "data": {
            "id": "finance",
            "name": "Finance & Accounting",
            "description": "...",
            "icon": "💰",
            "entity_types": [
                {
                    "id": "capex_proposal",
                    "name": "CapEx Proposal",
                    "entity_schema": {...}
                }
            ],
            "agents": [...]
        }
    }
    """
    try:
        service = DomainRegistryService(session)
        domain = await service.get_domain(
            domain_id=domain_id,
            include_entity_types=include_entity_types,
            include_agents=include_agents
        )
        
        return {
            "success": True,
            "message": f"Retrieved domain '{domain_id}'",
            "data": domain
        }
        
    except DomainNotFoundException as e:
        return {
            "success": False,
            "message": str(e),
            "errors": [str(e)],
            "data": None
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get domain: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Domain Entity Types
# ============================================================================
@router.get(
    "/{domain_id}/entity-types",
    summary="List entity types for domain",
    description="Get all entity types within a specific domain",
    response_model=Dict[str, Any]
)
async def get_domain_entity_types(
    domain_id: str = Path(..., description="Domain ID"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List all entity types for a specific domain.
    
    Example Response:
    {
        "success": true,
        "data": {
            "domain_id": "finance",
            "entity_types": [
                {
                    "id": "capex_proposal",
                    "name": "CapEx Proposal",
                    "description": "...",
                    "entity_schema": {...}
                },
                {
                    "id": "invoice",
                    "name": "Invoice",
                    "entity_schema": {...}
                }
            ],
            "total": 2
        }
    }
    """
    try:
        service = DomainRegistryService(session)
        entity_types = await service.list_entity_types(domain_id=domain_id)
        
        return {
            "success": True,
            "message": f"Retrieved {len(entity_types)} entity types for '{domain_id}'",
            "data": {
                "domain_id": domain_id,
                "entity_types": entity_types,
                "total": len(entity_types)
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get entity types: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Entity Type Details
# ============================================================================
@router.get(
    "/entity-types/{entity_type_id}",
    summary="Get entity type details",
    description="Get detailed information about a specific entity type",
    response_model=Dict[str, Any]
)
async def get_entity_type(
    entity_type_id: str = Path(..., description="Entity type ID"),
    domain_id: Optional[str] = Query(None, description="Optional domain filter"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get detailed information about an entity type.
    
    Example Response:
    {
        "success": true,
        "data": {
            "id": "capex_proposal",
            "domain_id": "finance",
            "name": "CapEx Proposal",
            "description": "...",
            "entity_schema": {
                "type": "object",
                "required": ["amount", "category"],
                "properties": {
                    "amount": {"type": "number", "minimum": 0},
                    "category": {"type": "string", "enum": ["equipment", "software"]}
                }
            }
        }
    }
    """
    try:
        service = DomainRegistryService(session)
        entity_type = await service.get_entity_type(
            entity_type_id=entity_type_id,
            domain_id=domain_id
        )
        
        return {
            "success": True,
            "message": f"Retrieved entity type '{entity_type_id}'",
            "data": entity_type
        }
        
    except EntityTypeNotFoundException as e:
        return {
            "success": False,
            "message": str(e),
            "errors": [str(e)],
            "data": None
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get entity type: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Search Entity Types
# ============================================================================
@router.get(
    "/entity-types/search",
    summary="Search entity types",
    description="Search entity types by name or description",
    response_model=Dict[str, Any]
)
async def search_entity_types(
    query: str = Query(..., min_length=1, description="Search query"),
    domain_id: Optional[str] = Query(None, description="Optional domain filter"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search entity types by name or description.
    
    Example Response:
    {
        "success": true,
        "data": {
            "query": "proposal",
            "results": [
                {
                    "id": "capex_proposal",
                    "domain_id": "finance",
                    "name": "CapEx Proposal",
                    "entity_schema": {...}
                }
            ],
            "total": 1
        }
    }
    """
    try:
        service = DomainRegistryService(session)
        results = await service.search_entity_types(
            query=query,
            domain_id=domain_id,
            limit=limit
        )
        
        return {
            "success": True,
            "message": f"Found {len(results)} matching entity types",
            "data": {
                "query": query,
                "results": results,
                "total": len(results)
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to search entity types: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Get Domain Statistics
# ============================================================================
@router.get(
    "/{domain_id}/statistics",
    summary="Get domain statistics",
    description="Get usage statistics for a domain",
    response_model=Dict[str, Any]
)
async def get_domain_statistics(
    domain_id: str = Path(..., description="Domain ID"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get usage statistics for a domain.
    
    Example Response:
    {
        "success": true,
        "data": {
            "domain_id": "finance",
            "domain_name": "Finance & Accounting",
            "entity_type_count": 3,
            "agent_count": 4,
            "workflow_count": 12,
            "active_workflow_runs": 5
        }
    }
    """
    try:
        service = DomainRegistryService(session)
        stats = await service.get_domain_statistics(domain_id=domain_id)
        
        return {
            "success": True,
            "message": f"Retrieved statistics for '{domain_id}'",
            "data": stats
        }
        
    except DomainNotFoundException as e:
        return {
            "success": False,
            "message": str(e),
            "errors": [str(e)],
            "data": None
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get statistics: {str(e)}",
            "errors": [str(e)],
            "data": None
        }

