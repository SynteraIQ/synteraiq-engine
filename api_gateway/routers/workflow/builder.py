"""
Workflow Builder Router

API endpoints for the visual workflow builder.
Uses the new type-safe transformation pipeline.

Endpoints:
- POST /workflows/builder - Create workflow from React Flow
- PUT /workflows/builder/{id} - Update workflow
- POST /workflows/builder/validate - Validate workflow structure
- POST /workflows/builder/preview - Preview transformation
"""

from typing import Dict, Any
from uuid import UUID
from fastapi import APIRouter, Body, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session

from core_platform.services.workflow.management.workflow_builder_service import WorkflowBuilderService

router = APIRouter(
    prefix="/workflows/builder",
    tags=["Workflow Builder"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# Create Workflow from Builder
# ============================================================================
@router.post(
    "",
    summary="Create workflow from visual builder",
    description="Transform React Flow JSON to executable workflow and save"
)
async def create_workflow_from_builder(
    request_data: Dict[str, Any] = Body(...),
    # _: bool = Depends(PermissionChecker("workflow.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Create a new workflow from React Flow visual builder.
    
    **Request Body:**
    ```json
    {
        "name": "CapEx Approval Flow",
        "description": "Workflow for capital expenditure approvals",
        "workflow_type": "approval",
        "react_flow_data": {
            "nodes": [...],
            "edges": [...],
            "viewport": {...}
        }
    }
    ```
    
    **Process:**
    1. Validates React Flow JSON structure (Pydantic)
    2. Transforms to executable format
    3. Validates business rules (cycles, dependencies, etc.)
    4. Saves both UI and executable definitions
    
    **Returns:**
    - Workflow ID and metadata
    - Step count and group information
    - Warnings (if any)
    - Transformation performance metrics
    """
    handler = ServiceHandler(session, current_user)
    
    # Extract request fields
    name = request_data.get("name")
    description = request_data.get("description")
    workflow_type = request_data.get("workflow_type", "visual_approval")
    react_flow_data = request_data.get("react_flow_data", {})
    include_warnings = request_data.get("include_warnings", True)
    
    # Validate required fields
    if not name:
        return {
            "success": False,
            "message": "Workflow name is required",
            "errors": ["Missing 'name' field"],
            "data": None
        }
    
    if not react_flow_data:
        return {
            "success": False,
            "message": "React Flow data is required",
            "errors": ["Missing 'react_flow_data' field"],
            "data": None
        }
    
    # Execute service
    service_result = await handler.execute_service(
        WorkflowBuilderService,
        "build_and_save_workflow",
        name=name,
        react_flow_data=react_flow_data,
        workspace_id=current_user.workspace_id,
        account_id=current_user.account_id,
        workflow_type=workflow_type,
        description=description,
        created_by=current_user.id,
        include_warnings=include_warnings
    )
    
    if not service_result.success:
        return {
            "success": False,
            "message": service_result.message,
            "errors": service_result.errors,
            "metadata": service_result.metadata,
            "data": None
        }
    
    workflow = service_result.data
    metadata = service_result.metadata or {}
    
    return {
        "success": True,
        "message": service_result.message,
        "data": {
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
        },
        "metadata": {
            "workflow_id": str(workflow.id),
            "step_count": metadata.get("step_count", 0),
            "group_count": metadata.get("group_count", 0),
            "node_count": metadata.get("node_count", 0),
            "transformation_duration_ms": metadata.get("transformation_duration_ms", 0),
            "warnings": metadata.get("warnings", []),
            "summary": metadata.get("summary", "")
        }
    }


# ============================================================================
# Update Workflow from Builder
# ============================================================================
@router.put(
    "/{workflow_id}",
    summary="Update workflow from visual builder",
    description="Update existing workflow with new React Flow JSON"
)
async def update_workflow_from_builder(
    workflow_id: UUID = Path(..., description="Workflow ID"),
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update existing workflow with new React Flow JSON.
    
    **Request Body:**
    ```json
    {
        "react_flow_data": {
            "nodes": [...],
            "edges": [...]
        }
    }
    ```
    
    **Process:**
    1. Validates new React Flow structure
    2. Transforms to executable format
    3. Validates business rules
    4. Updates workflow definition
    
    **Returns:**
    - Updated workflow metadata
    - Warnings (if any)
    """
    handler = ServiceHandler(session, current_user)
    
    react_flow_data = request_data.get("react_flow_data", {})
    include_warnings = request_data.get("include_warnings", True)
    
    if not react_flow_data:
        return {
            "success": False,
            "message": "React Flow data is required",
            "errors": ["Missing 'react_flow_data' field"],
            "data": None
        }
    
    service_result = await handler.execute_service(
        WorkflowBuilderService,
        "update_workflow_from_builder",
        workflow_id=workflow_id,
        react_flow_data=react_flow_data,
        updated_by=current_user.id,
        include_warnings=include_warnings
    )
    
    if not service_result.success:
        return {
            "success": False,
            "message": service_result.message,
            "errors": service_result.errors,
            "metadata": service_result.metadata,
            "data": None
        }
    
    workflow = service_result.data
    metadata = service_result.metadata or {}
    
    return {
        "success": True,
        "message": service_result.message,
        "data": {
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "is_active": workflow.is_active,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
        },
        "metadata": {
            "step_count": metadata.get("step_count", 0),
            "warnings": metadata.get("warnings", [])
        }
    }


# ============================================================================
# Validate Workflow Structure
# ============================================================================
@router.post(
    "/validate",
    summary="Validate workflow structure",
    description="Validate React Flow JSON without saving (for real-time validation)"
)
async def validate_workflow_structure(
    request_data: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Validate React Flow JSON without saving to database.
    
    Perfect for:
    - Real-time validation in the builder UI
    - Pre-submission checks
    - Testing workflow structures
    
    **Request Body:**
    ```json
    {
        "react_flow_data": {
            "nodes": [...],
            "edges": [...]
        },
        "workflow_name": "Test Workflow"  // optional
    }
    ```
    
    **Returns:**
    - Validation status (valid/invalid)
    - List of errors (if any)
    - List of warnings
    - Transformation metrics
    """
    handler = ServiceHandler(session, current_user)
    
    react_flow_data = request_data.get("react_flow_data", {})
    workflow_name = request_data.get("workflow_name")
    
    if not react_flow_data:
        return {
            "success": False,
            "message": "React Flow data is required",
            "errors": ["Missing 'react_flow_data' field"],
            "data": None
        }
    
    service_result = await handler.execute_service(
        WorkflowBuilderService,
        "validate_workflow_structure",
        react_flow_data=react_flow_data,
        workflow_name=workflow_name
    )
    
    if not service_result.success:
        return {
            "success": False,
            "message": service_result.message,
            "errors": service_result.errors,
            "data": service_result.metadata
        }
    
    return {
        "success": True,
        "message": service_result.message,
        "data": service_result.data,
        "metadata": service_result.metadata
    }


# ============================================================================
# Preview Transformation
# ============================================================================
@router.post(
    "/preview",
    summary="Preview workflow transformation",
    description="Get a summary of what the transformation would produce"
)
async def preview_transformation(
    request_data: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get a lightweight preview of transformation results.
    
    Useful for showing users what their visual workflow will become
    without performing full validation or saving.
    
    **Request Body:**
    ```json
    {
        "react_flow_data": {
            "nodes": [...],
            "edges": [...]
        }
    }
    ```
    
    **Returns:**
    - Step count
    - Group count
    - Node/edge statistics
    - Transformation summary
    """
    react_flow_data = request_data.get("react_flow_data", {})
    
    if not react_flow_data:
        return {
            "success": False,
            "message": "React Flow data is required",
            "errors": ["Missing 'react_flow_data' field"],
            "data": None
        }
    
    service = WorkflowBuilderService(session)
    summary = await service.get_transformation_summary(react_flow_data)
    
    return summary


# ============================================================================
# Get Workflow with UI Definition
# ============================================================================
@router.get(
    "/{workflow_id}",
    summary="Get workflow with UI definition",
    description="Get workflow by ID including React Flow JSON"
)
async def get_workflow_with_ui(
    workflow_id: UUID = Path(..., description="Workflow ID"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow by ID with full details including UI definition.
    
    Returns:
    - Workflow metadata
    - Executable definition (step groups, steps)
    - UI definition (React Flow JSON)
    - Settings and statistics
    """
    handler = ServiceHandler(session, current_user)
    
    # Use builder service to ensure we get visual workflows
    service = WorkflowBuilderService(session)
    workflow = await service.definition_repository.get_by_id(workflow_id)
    
    if not workflow:
        return {
            "success": False,
            "message": f"Workflow not found: {workflow_id}",
            "errors": ["Workflow does not exist"],
            "data": None
        }
    
    return {
        "success": True,
        "message": "Workflow retrieved successfully",
        "data": {
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "definition": workflow.definition,
            "ui_definition": workflow.ui_definition,  # type: ignore
            "settings": workflow.settings,
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None,
            "created_by": str(workflow.created_by) if workflow.created_by else None,
            "updated_by": str(workflow.updated_by) if workflow.updated_by else None
        }
    }

