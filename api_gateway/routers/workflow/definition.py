"""
Workflow Definition Router - Migrated to ServiceHandler

Workflow definition management with ServiceHandler pattern.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Query, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.workflow.definition import WorkflowDefinitionValidator
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.workflow import (
    WorkflowAuthoringService, 
    WorkflowExecutionService,
    WorkflowDefinitionSearchService
)

router = APIRouter(
    prefix="/workflows/definitions",
    tags=["Workflow Definitions"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# Helper Functions for Consistent Transformation
# ============================================================================
def transform_definition_to_response(definition: Any) -> Dict[str, Any]:
    """
    Transform a single workflow definition to response format using mapper.
    Ensures consistency between get, list, and search endpoints.
    """
    if definition is None:
        return None
    
    # Check if it's already a dict with enriched data or raw entity
    if isinstance(definition, dict):
        # Already enriched from service
        return WorkflowMapper.to_definition_detail_dict(definition)
    else:
        # Raw entity - use to_definition_dict for basic transformation
        return WorkflowMapper.to_definition_dict(definition)


def transform_definitions_to_response(definitions: List[Any]) -> List[Dict[str, Any]]:
    """
    Transform multiple workflow definitions to response format using mapper.
    Ensures consistency between list and search endpoints.
    """
    return [transform_definition_to_response(d) for d in definitions if d]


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
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Create a new workflow definition.

    - Creates definition in DRAFT status
    - Validates schema structure
    - Generates slug from name
    - Scoped to user's account and workspace
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Validate input
    validated_data = WorkflowDefinitionValidator.validate_create_definition(request_data)
    
    # Add user context
    validated_data.update({
        "account_id": current_user.account_id,
        "workspace_id": current_user.workspace_id,
        "created_by": current_user.id
    })
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowAuthoringService,
            method_name="create_workflow_definition",
            **validated_data
        )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
        )
    
    # Transform using consistent helper
    transformed_data = transform_definition_to_response(service_result.data)
    
    return handler.success_response(
        data=transformed_data,
        message="Workflow definition created successfully",
        status_code=201
    )


# ============================================================================
# List Workflow Definitions
# ============================================================================
@router.get("")
async def list_workflow_definitions(
    status: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    search: Optional[str] = Query(None, description="Search by name or description"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List workflow definitions with pagination and filtering.
    
    - Returns definitions scoped to user's workspace
    - Supports filtering by status and category
    - Includes search by name or description
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    service_result = await handler.execute_service(
        service_class=WorkflowAuthoringService,
        method_name="list_workflow_definitions",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        status=status,
        category=category,
        search=search,
        limit=page_size,
        offset=offset
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )
    
    # Transform items using consistent helper
    items = transform_definitions_to_response(service_result.data.get("items", []))
    
    total = service_result.data.get("total", 0)
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workflow definitions",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            },
            "filters": {
                "status": status,
                "category": category,
                "search": search
            }
        }
    )


# ============================================================================
# Search Workflow Definitions (GET)
# ============================================================================
@router.get("/search")
async def search_workflow_definitions_get(
    # Text search
    search: Optional[str] = Query(None, description="Search in name, description"),
    # Filters
    status: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    version: Optional[str] = Query(None, description="Filter by version"),
    # Date range
    date_from: Optional[datetime] = Query(None, description="Filter definitions from date"),
    date_to: Optional[datetime] = Query(None, description="Filter definitions to date"),
    # Sorting
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    # Pagination
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    # Dependencies
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Search workflow definitions with query parameters."""
    
    handler = ServiceHandler(session, current_user)
    
    # Use service to build search request - no business logic in router
    search_req = WorkflowDefinitionSearchService.build_search_request_from_params(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search=search,
        status=status,
        category=category,
        is_active=is_active,
        version=version,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size
    )
    
    # Execute search
    search_service = WorkflowDefinitionSearchService(session)
    service_result = await search_service.search(search_req)
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )
    
    # Transform results using common helper
    items = transform_definitions_to_response(service_result.data.get("items", []))
    
    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workflow definitions matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            },
            "search": {
                "term": search,
                "filters": search_req.filters
            }
        }
    )


# ============================================================================
# Search Workflow Definitions (POST)
# ============================================================================
@router.post("/search")
async def search_workflow_definitions(
    search_request: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search workflow definitions with advanced filtering and text search.
    
    Request body example:
    {
        "search_term": "approval",
        "filters": {
            "status": "published",
            "category": "finance",
            "is_active": true
        },
        "sort_by": "created_at",
        "sort_order": "desc",
        "page": 1,
        "page_size": 20
    }
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Use service to build search request - no business logic in router
    search_req = WorkflowDefinitionSearchService.build_search_request_from_body(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search_body=search_request
    )
    
    # Execute search
    search_service = WorkflowDefinitionSearchService(session)
    service_result = await search_service.search(search_req)
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )
    
    # Transform results using common helper
    items = transform_definitions_to_response(service_result.data.get("items", []))
    
    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workflow definitions matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            },
            "search": {
                "term": search_request.get("search_term"),
                "filters": search_request.get("filters", {})
            }
        }
    )


# ============================================================================
# Get Search Metadata
# ============================================================================
@router.get("/search/metadata")
async def get_workflow_definition_search_metadata(
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get search metadata for workflow definitions.
    
    Returns available filter options, field mappings, and statistics
    that can be used to build search interfaces.
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Get metadata from search service
    search_service = WorkflowDefinitionSearchService(session)
    service_result = await search_service.get_search_metadata(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "METADATA_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data,
        message="Search metadata retrieved successfully",
        meta={
            "generated_at": datetime.now().isoformat(),
            "workspace_id": str(current_user.workspace_id)
        }
    )


# ============================================================================
# Get Workflow Definition
# ============================================================================
@router.get("/{definition_id}")
async def get_workflow_definition(
    definition_id: UUID,
    include_stats: bool = Query(False, description="Include execution statistics"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow definition details.
    
    - Returns full definition with schema
    - Optionally includes execution statistics
    - Verifies user has access to the workspace
    """
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkflowAuthoringService,
        method_name="get_workflow_definition",
        definition_id=definition_id,
        account_id=current_user.account_id,
        include_stats=include_stats
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "GET_ERROR"
            )
    
    return handler.success_response(
        data=transform_definition_to_response(service_result.data),
        message="Workflow definition retrieved"
    )


# ============================================================================
# Update Workflow Definition
# ============================================================================
@router.put("/{definition_id}")
async def update_workflow_definition(
    definition_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update workflow definition.
    
    - Only DRAFT definitions can be updated
    - Validates schema changes
    - Updates version if published
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Validate input
    validated_data = WorkflowDefinitionValidator.validate_update_definition(request_data)
    
    # Add updater context
    validated_data["updated_by"] = current_user.id
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowAuthoringService,
            method_name="update_workflow_definition",
            definition_id=definition_id,
            account_id=current_user.account_id,
            **validated_data
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        elif "cannot update" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="UPDATE_FORBIDDEN",
                status_code=403
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "UPDATE_ERROR"
            )
    
    return handler.success_response(
        data=transform_definition_to_response(service_result.data),
        message="Workflow definition updated successfully"
    )


# ============================================================================
# Delete Workflow Definition
# ============================================================================
@router.delete("/{definition_id}")
async def delete_workflow_definition(
    definition_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Delete workflow definition.
    
    - Only DRAFT definitions can be deleted
    - Published definitions are archived instead
    - Soft delete preserves data
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowAuthoringService,
            method_name="delete_workflow_definition",
            definition_id=definition_id,
            account_id=current_user.account_id,
            deleted_by=current_user.id
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        elif "cannot delete" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="DELETE_FORBIDDEN",
                status_code=403
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "DELETE_ERROR"
            )
    
    return handler.success_response(
        message="Workflow definition deleted successfully"
    )


# ============================================================================
# Publish Workflow Definition
# ============================================================================
@router.post("/{definition_id}/publish")
async def publish_workflow_definition(
    definition_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("workflow.publish")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Publish workflow definition.
    
    - Changes status from DRAFT to PUBLISHED
    - Makes definition available for execution
    - Locks definition from further edits
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Validate publish data
    validated_data = WorkflowDefinitionValidator.validate_publish_definition(request_body)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowAuthoringService,
            method_name="publish_workflow_definition",
            definition_id=definition_id,
            account_id=current_user.account_id,
            published_by=current_user.id,
            **validated_data
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        elif "already published" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="ALREADY_PUBLISHED",
                status_code=409
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "PUBLISH_ERROR"
            )
    
    return handler.success_response(
        data=transform_definition_to_response(service_result.data),
        message="Workflow definition published successfully"
    )


# ============================================================================
# Archive Workflow Definition
# ============================================================================
@router.post("/{definition_id}/archive")
async def archive_workflow_definition(
    definition_id: UUID,
    reason: str = Body(..., description="Reason for archiving"),
    _: bool = Depends(PermissionChecker("workflow.archive")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Archive workflow definition.
    
    - Changes status to ARCHIVED
    - Prevents new executions
    - Preserves historical data
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowAuthoringService,
            method_name="archive_workflow_definition",
            definition_id=definition_id,
            account_id=current_user.account_id,
            archived_by=current_user.id,
            reason=reason
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        elif "cannot archive" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="ARCHIVE_FORBIDDEN",
                status_code=403
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "ARCHIVE_ERROR"
            )
    
    return handler.success_response(
        message="Workflow definition archived successfully"
    )


# ============================================================================
# Clone Workflow Definition
# ============================================================================
@router.post("/{definition_id}/clone")
async def clone_workflow_definition(
    definition_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Clone an existing workflow definition.
    
    - Creates new DRAFT definition
    - Copies schema and configuration
    - Updates name to avoid conflicts
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Validate clone data
    validated_data = WorkflowDefinitionValidator.validate_clone_definition(request_body)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowAuthoringService,
            method_name="clone_workflow_definition",
            definition_id=definition_id,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            created_by=current_user.id,
            **validated_data
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "CLONE_ERROR"
            )
    
    return handler.success_response(
        data=transform_definition_to_response(service_result.data),
        message="Workflow definition cloned successfully",
        status_code=201
    )


# ============================================================================
# Validate Workflow Schema
# ============================================================================
@router.post("/validate")
async def validate_workflow_schema(
    schema_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Validate workflow schema without creating definition.
    
    - Checks schema structure
    - Validates transitions
    - Returns validation errors if any
    """
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkflowAuthoringService,
        method_name="validate_workflow_schema",
        schema=schema_data
    )
    
    if not service_result.success:
        return handler.success_response(
            data={
                "valid": False,
                "errors": service_result.errors or [service_result.message]
            },
            message="Schema validation failed"
        )
    
    return handler.success_response(
        data={
            "valid": True,
            "errors": []
        },
        message="Schema is valid"
    )


# ============================================================================
# Get Workflow Statistics
# ============================================================================
@router.get("/{definition_id}/statistics")
async def get_workflow_statistics(
    definition_id: UUID,
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    _: bool = Depends(PermissionChecker("workflow.analytics")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get execution statistics for workflow definition.
    
    - Total executions
    - Success/failure rates
    - Average completion time
    - Step-level statistics
    """
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="get_workflow_statistics",
        definition_id=definition_id,
        account_id=current_user.account_id,
        days=days
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "STATS_ERROR"
            )
    
    return handler.success_response(
        data=service_result.data,
        message="Statistics retrieved successfully"
    )


# ============================================================================
# Export Workflow Definition
# ============================================================================
@router.get("/{definition_id}/export")
async def export_workflow_definition(
    definition_id: UUID,
    format: str = Query("json", pattern="^(json|yaml)$", description="Export format"),
    _: bool = Depends(PermissionChecker("workflow.export")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Export workflow definition to JSON or YAML.
    
    - Includes full schema and configuration
    - Can be used for backup or migration
    - Strips sensitive information
    """
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkflowAuthoringService,
        method_name="export_workflow_definition",
        definition_id=definition_id,
        account_id=current_user.account_id,
        format=format
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow definition {definition_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "EXPORT_ERROR"
            )
    
    return handler.success_response(
        data=service_result.data,
        message=f"Workflow definition exported as {format.upper()}"
    )


# ============================================================================
# Import Workflow Definition
# ============================================================================
@router.post("/import")
async def import_workflow_definition(
    import_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Import workflow definition from JSON/YAML.
    
    - Creates new DRAFT definition
    - Validates imported schema
    - Updates ownership to current user
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Add user context
    import_data.update({
        "account_id": current_user.account_id,
        "workspace_id": current_user.workspace_id,
        "created_by": current_user.id
    })
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowAuthoringService,
            method_name="import_workflow_definition",
            **import_data
        )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "IMPORT_ERROR",
            status_code=422
        )
    
    return handler.success_response(
        data=transform_definition_to_response(service_result.data),
        message="Workflow definition imported successfully",
        status_code=201
    )