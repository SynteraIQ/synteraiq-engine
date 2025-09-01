"""
Workflow Definition Router - Migrated to UnifiedHandler

Workflow definition management with complete UnifiedHandler integration.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends

from api_gateway.dependencies.unified_handler import (
    UnifiedHandler,
    PaginationParams,
    OperationMode,
    IsolationLevel,
    get_handler,
    readonly_handler,
    transactional_handler,
    cached_handler,
    bulk_handler,
    get_pagination
)
from api_gateway.validators.workflow.definition import WorkflowDefinitionValidator
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.workflow import WorkflowAuthoringService, WorkflowExecutionService

router = APIRouter(
    prefix="/workflows/definitions",
    tags=["Workflow Definitions"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# Create Workflow Definition
# ============================================================================
@router.post(
    "",
    summary="Create workflow definition",
    description="Create a new workflow definition in draft status"
)
async def create_workflow_definition(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """
    Create a new workflow definition.

    - Creates definition in DRAFT status
    - Validates schema structure
    - Generates slug from name
    - Scoped to user's account and workspace
    """
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkflowDefinitionValidator.validate_create_definition
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    # Add user context
    validated_data.update({
        "account_id": handler.current_user.account_id,
        "workspace_id": handler.current_user.workspace_id,
        "created_by": handler.current_user.id
    })
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).create_workflow_definition,
        operation_name="create_workflow_definition",
        with_transaction=True,
        **validated_data
    )
    
    return handler.success(
        data=WorkflowMapper.to_definition_detail_dict(result),
        message="Workflow definition created successfully"
    )


# ============================================================================
# List Workflow Definitions
# ============================================================================
@router.get("")
async def list_workflow_definitions(
    status: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    search: Optional[str] = Query(None, description="Search by name or description"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(60))  # 1 minute cache
) -> Dict[str, Any]:
    """List workflow definitions with pagination and filtering."""
    
    filters = {}
    if status:
        filters["status"] = status
    if category:
        filters["category"] = category
    if search:
        filters["search"] = search
    
    return await handler.paginate(
        operation=handler.service(WorkflowAuthoringService).list_workflow_definitions,
        pagination=pagination,
        mapper=WorkflowMapper.to_definition_list_item,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        **filters
    )


# ============================================================================
# Get Workflow Definition
# ============================================================================
@router.get("/{definition_id}")
async def get_workflow_definition(
    definition_id: UUID,
    include_schema: bool = Query(True, description="Include workflow schema"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """Get workflow definition details."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).get_workflow_definition,
        operation_name="get_workflow_definition",
        with_cache=True,
        definition_id=definition_id,
        account_id=handler.current_user.account_id,
        include_schema=include_schema
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return WorkflowMapper.to_definition_detail_dict(result)


# ============================================================================
# Update Workflow Definition
# ============================================================================
@router.put("/{definition_id}")
async def update_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update workflow definition."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkflowDefinitionValidator.validate_update_definition
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).update_workflow_definition,
        operation_name="update_workflow_definition",
        with_transaction=True,
        definition_id=definition_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return handler.success(
        data=WorkflowMapper.to_definition_detail_dict(result),
        message="Workflow definition updated successfully"
    )


# ============================================================================
# Delete Workflow Definition
# ============================================================================
@router.delete("/{definition_id}")
async def delete_workflow_definition(
    definition_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.delete")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Soft delete a workflow definition."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).delete_workflow_definition,
        operation_name="delete_workflow_definition",
        with_transaction=True,
        definition_id=definition_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return handler.success(
        message="Workflow definition deleted successfully"
    )


# ============================================================================
# Publish Workflow Definition
# ============================================================================
@router.post("/{definition_id}/publish")
async def publish_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("workflow.publish")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Publish a workflow definition."""
    
    version_notes = request_data.get("version_notes", "")
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).publish_workflow_definition,
        operation_name="publish_workflow_definition",
        with_transaction=True,
        definition_id=definition_id,
        account_id=handler.current_user.account_id,
        version_notes=version_notes
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return handler.success(
        data=WorkflowMapper.to_definition_detail_dict(result),
        message="Workflow definition published successfully"
    )


# ============================================================================
# Unpublish Workflow Definition
# ============================================================================
@router.post("/{definition_id}/unpublish")
async def unpublish_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("workflow.publish")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Unpublish a workflow definition."""
    
    reason = request_data.get("reason", "Unpublished by user")
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).unpublish_workflow_definition,
        operation_name="unpublish_workflow_definition",
        with_transaction=True,
        definition_id=definition_id,
        account_id=handler.current_user.account_id,
        reason=reason
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return handler.success(
        data=WorkflowMapper.to_definition_detail_dict(result),
        message="Workflow definition unpublished successfully"
    )


# ============================================================================
# Clone Workflow Definition
# ============================================================================
@router.post("/{definition_id}/clone")
async def clone_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Clone a workflow definition."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkflowDefinitionValidator.validate_clone_definition
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).clone_workflow_definition,
        operation_name="clone_workflow_definition",
        with_transaction=True,
        definition_id=definition_id,
        account_id=handler.current_user.account_id,
        created_by=handler.current_user.id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return handler.success(
        data=WorkflowMapper.to_definition_detail_dict(result),
        message="Workflow definition cloned successfully"
    )


# ============================================================================
# Workflow Definition Versions
# ============================================================================
@router.get("/{definition_id}/versions")
async def get_workflow_definition_versions(
    definition_id: UUID,
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get all versions of a workflow definition."""
    
    return await handler.paginate(
        operation=handler.service(WorkflowAuthoringService).get_definition_versions,
        pagination=pagination,
        mapper=WorkflowMapper.to_version_item,
        definition_id=definition_id,
        account_id=handler.current_user.account_id
    )


# ============================================================================
# Get Specific Version
# ============================================================================
@router.get("/{definition_id}/versions/{version}")
async def get_workflow_definition_version(
    definition_id: UUID,
    version: str,
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get a specific version of workflow definition."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).get_definition_version,
        operation_name="get_definition_version",
        with_cache=True,
        definition_id=definition_id,
        version=version,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workflow definition version", f"{definition_id}:{version}")
    
    return WorkflowMapper.to_definition_detail_dict(result)


# ============================================================================
# Validate Workflow Schema
# ============================================================================
@router.post("/{definition_id}/validate")
async def validate_workflow_schema(
    definition_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.update")),
    handler: UnifiedHandler = Depends(readonly_handler)
) -> Dict[str, Any]:
    """Validate workflow definition schema."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).validate_workflow_schema,
        operation_name="validate_workflow_schema",
        definition_id=definition_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return handler.success(
        data=result,
        message="Schema validation completed"
    )


# ============================================================================
# Get Workflow Templates
# ============================================================================
@router.get("/templates/list")
async def get_workflow_templates(
    category: Optional[str] = Query(None, description="Filter by category"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get available workflow templates."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).get_workflow_templates,
        operation_name="get_workflow_templates",
        with_cache=True,
        category=category
    )
    
    return handler.success(
        data=result,
        message="Templates retrieved successfully"
    )


# ============================================================================
# Create from Template
# ============================================================================
@router.post("/templates/{template_id}/create")
async def create_from_template(
    template_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create workflow definition from template."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkflowDefinitionValidator.validate_create_from_template
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    # Add user context
    validated_data.update({
        "account_id": handler.current_user.account_id,
        "workspace_id": handler.current_user.workspace_id,
        "created_by": handler.current_user.id
    })
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).create_from_template,
        operation_name="create_from_template",
        with_transaction=True,
        template_id=template_id,
        **validated_data
    )
    
    return handler.success(
        data=WorkflowMapper.to_definition_detail_dict(result),
        message="Workflow definition created from template successfully"
    )


# ============================================================================
# Workflow Definition Statistics
# ============================================================================
@router.get("/statistics/summary")
async def get_workflow_definition_statistics(
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    _: bool = Depends(PermissionChecker("workflow.analytics")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get workflow definition statistics."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).get_definition_statistics,
        operation_name="get_definition_statistics",
        with_cache=True,
        account_id=handler.current_user.account_id,
        workspace_id=workspace_id or handler.current_user.workspace_id
    )
    
    return handler.success(
        data=result,
        message="Statistics retrieved successfully"
    )


# ============================================================================
# Export Workflow Definition
# ============================================================================
@router.get("/{definition_id}/export")
async def export_workflow_definition(
    definition_id: UUID,
    format: str = Query("json", regex="^(json|yaml)$", description="Export format"),
    version: Optional[str] = Query(None, description="Specific version to export"),
    _: bool = Depends(PermissionChecker("workflow.export")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Export workflow definition."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowAuthoringService).export_workflow_definition,
        operation_name="export_workflow_definition",
        with_cache=True,
        definition_id=definition_id,
        account_id=handler.current_user.account_id,
        format=format,
        version=version
    )
    
    if not result:
        return handler.not_found("Workflow definition", definition_id)
    
    return handler.success(
        data=result,
        message="Export completed successfully"
    )