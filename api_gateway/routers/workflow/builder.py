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
from api_gateway.contracts.workflow.builder_contracts import (
    WorkflowCreateRequest,
    UpdateWorkflowRequest,
    WorkflowDefinitionResponse
)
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


# ============================================================================
# Get Latest CAPEX Workflow
# ============================================================================
@router.get(
    "/",
    summary="Get latest workflow by type",
    description="Returns the latest active workflow of the specified type with React Flow JSON"
)
async def get_latest_workflow_by_type(
    # _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    workflow_type: str = Query(..., description="Workflow type")
) -> Dict[str, Any]:
    """
    Get the latest active workflow by type.
    
    Returns the most recently updated workflow of the specified type.
    If no active workflow exists, returns the latest inactive workflow.
    
    Args:
        workflow_type: Type of workflow (e.g., 'capex_approval')
    """
    handler = ServiceHandler(session, current_user)
    
    # Get latest workflow by type
    service_result = await handler.execute_service(
        service_class=WorkflowBuilderService,
        method_name="get_latest_workflow_by_type",
        workspace_id=current_user.workspace_id,
        account_id=current_user.account_id,
        workflow_type=workflow_type
        # account_id=UUID("1fe069cd-81f5-4547-9551-1be23edf8ade"),
        # workspace_id=UUID("4a02f2fa-da4d-468e-a518-7b3c1d93eab1"),
        # workflow_type="capex_approval"
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "WORKFLOW_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND
        )
    
    workflow = service_result.data
    
    # Build response with React Flow JSON and executable definition
    return handler.success_response(
        data={
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "react_flow": workflow.ui_definition,  # React Flow JSON
            "definition": workflow.definition,  # Executable format
            "settings": workflow.settings,
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None,
            "created_by": str(workflow.created_by) if workflow.created_by else None,
            "updated_by": str(workflow.updated_by) if workflow.updated_by else None
        },
        message=service_result.message,
        meta=service_result.metadata
    )


# ============================================================================
# Get Workflow by ID
# ============================================================================
@router.get(
    "/{workflow_id}",
    summary="Get workflow by ID",
    description="Returns a specific workflow definition by ID with React Flow JSON"
)
async def get_workflow_by_id(
    workflow_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get a specific workflow definition by ID.
    
    Returns both the React Flow JSON (ui_definition) and the executable
    workflow definition for the specified workflow.
    
    Args:
        workflow_id: UUID of the workflow definition
        
    Returns:
        Workflow definition with React Flow JSON and executable format
    """
    handler = ServiceHandler(session, current_user)
    
    # Get workflow by ID
    service_result = await handler.execute_service(
        service_class=WorkflowBuilderService,
        method_name="get_workflow_by_id",
        workflow_id=workflow_id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "WORKFLOW_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND
        )
    
    workflow = service_result.data
    
    # Build response
    return handler.success_response(
        data={
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "react_flow": workflow.ui_definition,  # React Flow JSON
            "definition": workflow.definition,  # Executable format
            "settings": workflow.settings,
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None,
            "created_by": str(workflow.created_by) if workflow.created_by else None,
            "updated_by": str(workflow.updated_by) if workflow.updated_by else None
        },
        message=service_result.message,
        meta=service_result.metadata
    )


# ============================================================================
# Create CAPEX Workflow
# ============================================================================
@router.post(
    "/",
    summary="Create New Workflow",
    description="Creates a new workflow of the specified type from React Flow JSON with validation",
    status_code=status.HTTP_201_CREATED
)
async def create_new_workflow(
    request: WorkflowCreateRequest = Body(...),
    # _: bool = Depends(PermissionChecker("workflow.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Create a new workflow from React Flow JSON.
    
    This endpoint:
    1. Validates the React Flow structure
    2. Transforms to executable workflow format
    3. Validates business rules
    4. Saves both React Flow JSON and executable definition
    
    Request body:
    ```json
    {
        "name": "Approval Flow",
        "description": "Approval workflow",
        "workflow_type": "capex_approval",
        "react_flow": {
            "nodes": [...],
            "edges": [...]
        }
    }
    ```
    
    Returns the created workflow with both React Flow JSON and executable format.
    If validation fails, returns detailed error messages.
    """
    handler = ServiceHandler(session, current_user)
    
    # Create workflow using builder service (validates + transforms + saves)
    service_result = await handler.execute_service(
        service_class=WorkflowBuilderService,
        method_name="build_and_save_workflow",
        name=request.name,
        react_flow_data={"react_flow": request.react_flow},
        workspace_id=current_user.workspace_id,
        account_id=current_user.account_id,
        workflow_type="capex_approval",  # Hardcoded for now
        description=request.description,
        created_by=current_user.id,
        include_warnings=True
    )
    
    if not service_result.success:
        # Return validation errors
        return handler.success_response(
            data={
                "success": False,
                "errors": service_result.errors,
                "failed_stage": service_result.metadata.get("failed_stage") if service_result.metadata else None
            },
            message=service_result.message,
            meta=service_result.metadata,
        )
    
    workflow = service_result.data
    
    # Build response
    return handler.success_response(
        data={
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "react_flow": workflow.ui_definition,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None,
            "created_by": str(workflow.created_by) if workflow.created_by else None,
            "updated_by": str(workflow.updated_by) if workflow.updated_by else None
        },
        message=service_result.message,
        meta=service_result.metadata,
    )


# ============================================================================
# Update Workflow
# ============================================================================
@router.put(
    "/{workflow_id}",
    summary="Update workflow",
    description="Updates an existing workflow with new React Flow JSON"
)
async def update_workflow(
    workflow_id: UUID,
    request: UpdateWorkflowRequest = Body(...),
    _: bool = Depends(PermissionChecker("workflow.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update an existing workflow with new React Flow JSON.
    
    This endpoint:
    1. Validates the new React Flow structure
    2. Transforms to executable workflow format
    3. Validates business rules
    4. Updates both React Flow JSON and executable definition
    
    Request body:
    ```json
    {
        "react_flow": {
            "nodes": [...],
            "edges": [...]
        },
        "workflow_type": "approval"
    }
    ```
    
    Returns the updated workflow with both React Flow JSON and executable format.
    If validation fails, returns detailed error messages.
    """
    handler = ServiceHandler(session, current_user)
    
    # Update workflow using builder service (validates + transforms + updates)
    service_result = await handler.execute_service(
        service_class=WorkflowBuilderService,
        method_name="update_workflow_from_builder",
        workflow_id=workflow_id,
        react_flow_data={"react_flow": request.react_flow},
        updated_by=current_user.id,
        include_warnings=True
    )
    
    if not service_result.success:
        # Check if it's a not found error
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="WORKFLOW_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND
            )
        
        # Return validation errors
        return handler.success_response(
            data={
                "success": False,
                "errors": service_result.errors,
                "failed_stage": service_result.metadata.get("failed_stage") if service_result.metadata else None
            },
            message=service_result.message,
            meta=service_result.metadata,
        )
    
    workflow = service_result.data
    
    # Build response
    return handler.success_response(
        data={
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "react_flow": workflow.ui_definition,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None,
            "created_by": str(workflow.created_by) if workflow.created_by else None,
            "updated_by": str(workflow.updated_by) if workflow.updated_by else None
        },
        message=service_result.message,
        meta=service_result.metadata
    )
