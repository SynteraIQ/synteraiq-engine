"""
Workflow Builder Router

API endpoints to support React Flow visual workflow builder.
Provides agent types from registry and workflow validation.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow import WorkflowBuilderService

router = APIRouter(
    prefix="/workflows/builder",
    tags=["Workflow Builder"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# Get Agent Types from Registry
# ============================================================================
@router.get(
    "/agents",
    summary="Get available agent types",
    description="Returns all registered agents from the agent registry"
)
async def get_agent_types(
    domain: Optional[str] = Query(None, description="Filter by domain (e.g., 'finance', 'hr')"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get all available agent types from the agent registry.
    
    Returns agent configurations including:
    - Agent ID, name, and description
    - Agent type (core, domain, custom)
    - Domain (if applicable)
    - Input/output schemas (JSON Schema format)
    - Version information
    
    This endpoint pulls directly from the agent registry to ensure
    the frontend always has the latest agent configurations.
    
    Args:
        domain: Optional domain filter (e.g., 'finance', 'hr', 'procurement')
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Execute service
    service_result = await handler.execute_service(
        service_class=WorkflowBuilderService,
        method_name="get_agent_types",
        workspace_id=current_user.workspace_id,
        domain=domain
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "GET_AGENTS_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data,
        message=service_result.message,
        meta=service_result.metadata
    )


# ============================================================================
# Validate Workflow Schema
# ============================================================================
@router.post(
    "/validate",
    summary="Validate workflow schema",
    description="Validates React Flow JSON structure before saving"
)
async def validate_workflow(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Validate React Flow workflow JSON.
    
    Performs comprehensive validation including:
    - Structure validation (nodes, edges, start/end nodes)
    - Business rules validation (role/user assignments, timeouts)
    - Graph validation (no cycles, no orphaned nodes, all nodes reachable)
    
    Request body:
    ```json
    {
        "react_flow": {
            "nodes": [...],
            "edges": [...]
        },
        "workflow_name": "Optional workflow name"
    }
    ```
    
    Returns validation result with errors and warnings.
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Extract React Flow data
    react_flow_data = request_data.get("react_flow", request_data)
    workflow_name = request_data.get("workflow_name")
    
    # Execute validation using existing method
    service_result = await handler.execute_service(
        service_class=WorkflowBuilderService,
        method_name="validate_workflow_structure",
        react_flow_data=react_flow_data,
        workflow_name=workflow_name
    )
    
    if not service_result.success:
        # Validation failed - return detailed error information
        return handler.success_response(  # Return 200 with validation errors
            data={
                "valid": False,
                "errors": service_result.errors,
                **service_result.metadata
            },
            message=service_result.message,
            meta=service_result.metadata
        )
    
    # Validation succeeded
    return handler.success_response(
        data={
            "valid": True,
            **service_result.data
        },
        message=service_result.message,
        meta=service_result.metadata
    )
