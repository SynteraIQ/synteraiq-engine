"""
AOP Router - Migrated to ServiceHandler

Annual Operating Plan router with ServiceHandler integration.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Query, Body, File, UploadFile, Form, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
import io

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user, get_user_default_workspace
from api_gateway.dependencies.context_resolver import ResolvedContext, resolve_context
from core_platform.db.async_session import get_async_session
from api_gateway.contracts.v1.finance.capex.aop import AOPProjectMetadataResponse
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams,
    SearchParams,
    PaginationMeta
)
from api_gateway.validators.finance.capex.aop import AOPValidator
from api_gateway.mappers.finance.capex.aop import AOPMapper
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
from core_platform.utils.logging import get_logger

from core_platform.services.finance.capex import AOPProjectService, AOPUploadService
from core_platform.services.finance.capex.aop_project_search_service import (
    AOPProjectSearchService
)
from core_platform.services.finance.capex.aop_upload_search_service import (
    AOPUploadHistorySearchService
)

from core_platform.services.base_search_service import SearchRequest


logger = get_logger(__name__)

# Router with playbook_slug in path for path-based routing
router = APIRouter(prefix="/playbooks/{playbook_slug}/aop", tags=["AOP"])


# ============================================================================
# Helper Functions
# ============================================================================
def transform_project_entities_to_response(entities: List[Any]) -> List[Dict[str, Any]]:
    """
    Transform project entities (or dict-like objects) to response format using mapper.
    This ensures consistency between list and search endpoints.
    """
    transformed_items = []

    for entity in entities:
        try:
            # If it's already a dict from the search service
            if isinstance(entity, dict):
                # Use the mapper's to_project_dict method which handles dicts
                response_dict = AOPMapper.to_project_dict(entity)
            else:
                # It's an entity, use to_project_response which returns a dict
                response_dict = AOPMapper.to_project_response(entity)

            # Remove any response metadata fields that shouldn't be in list items
            for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
                response_dict.pop(field, None)

            transformed_items.append(response_dict)
        except Exception as e:
            logger.warning(f"Failed to transform project entity: {e}")
            continue

    return transformed_items


# REMOVED: User lookup moved to service layer


# REMOVED: Transformation logic moved to service layer
# The service now handles all transformation internally using AOPMapper


# ============================================================================
# List AOP Projects
# ============================================================================
@router.get("/projects")
async def list_aop_projects(
    ctx: ResolvedContext = Depends(resolve_context),
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    status: Optional[str] = Query(None, description="Filter by status"),
    year: Optional[int] = Query(None, description="Filter by year"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("capex.project.read"))
) -> Dict[str, Any]:
    """
    List AOP projects with pagination and filtering.

    Uses path-based routing: /playbooks/{playbook_slug}/aop/projects
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    # Use resolved context from path
    # ctx.playbook_id and ctx.workspace_id are already resolved and validated
    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="list_projects",
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,  # From resolved context
        playbook_id=ctx.playbook_id,    # From resolved context
        search=search.search,
        status=status,
        fiscal_year=year,
        limit=pagination.limit,
        offset=pagination.offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )

    # Transform items using the helper function
    items = service_result.data.get("items", [])
    transformed_items = transform_project_entities_to_response(items)

    total = service_result.data.get("total", 0)

    return handler.success_response(
        data=transformed_items,
        message=f"Found {len(transformed_items)} AOP projects",
        meta={
            "pagination": PaginationMeta.from_request(
                page=pagination.page,
                page_size=pagination.page_size,
                total=total
            ).model_dump(),
            "filters_applied": {
                "status": status,
                "year": year,
                "search": search.search,
                "search_fields": search.search_fields
            }
        }
    )


# ============================================================================
# Search AOP Projects (GET) - Query Parameters
# ============================================================================
@router.get("/projects/search")
async def search_aop_projects_get(
    ctx: ResolvedContext = Depends(resolve_context),
    # Text search
    search: Optional[str] = Query(None, description="Search in project number, name, description"),
    # Filters
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    type: Optional[str] = Query(None, description="Filter by type"),
    nature: Optional[str] = Query(None, description="Filter by nature"),
    # Sorting
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    # Pagination
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    # Dependencies
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search AOP projects with query parameters.

    Uses path-based routing: /playbooks/{playbook_slug}/aop/projects/search
    Playbook and workspace context automatically resolved from URL.
    """

    handler = ServiceHandler(session, current_user)

    # Build SearchRequest from query params
    filters = {}
    if status:
        filters["status"] = status
    if priority:
        filters["priority"] = priority
    if type:
        filters["type"] = type
    if nature:
        filters["nature"] = nature

    search_req = SearchRequest(
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,  # From resolved context (workspace scoping is sufficient)
        search_term=search or "",
        filters=filters,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size
    )

    # Execute search
    service_result = await handler.execute_service(
        service_class=AOPProjectSearchService,
        method_name="search",
        request=search_req
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code="SEARCH_ERROR"
        )

    # Transform results using the helper function
    items = service_result.data.get("items", [])
    transformed_items = transform_project_entities_to_response(items)

    return handler.success_response(
        data=transformed_items,
        message=service_result.message,
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total_count", 0),
                "total_pages": service_result.data.get("total_pages", 1),
                "has_next": service_result.data.get("has_next", False),
                "has_prev": service_result.data.get("has_prev", False)
            },
            "applied_filters": service_result.data.get("applied_filters", {}),
            "search_metadata": service_result.data.get("metadata", {})
        }
    )


# ============================================================================
# Search AOP Projects (POST) - Request Body
# ============================================================================
# TODO: UNUSED - Mark for deletion. Frontend uses GET /projects/search endpoint only.
#       This POST variant is not called by any frontend code.
@router.post("/projects/search")
async def search_aop_projects(
    search_request: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search AOP projects with advanced filters and sorting.

    Request body example:
    {
        "search_term": "project name",
        "filters": {
            "status": "active",
            "priority": "high",
            "type": "infrastructure",
            "nature": "new"
        },
        "sort_by": "created_at",
        "sort_order": "desc",
        "page": 1,
        "page_size": 20
    }
    """

    handler = ServiceHandler(session, current_user)


    search_req = SearchRequest(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search_term=search_request.get("search_term", ""),
        filters=search_request.get("filters", {}),
        sort_by=search_request.get("sort_by", "created_at"),
        sort_order=search_request.get("sort_order", "desc"),
        page=search_request.get("page", 1),
        page_size=search_request.get("page_size", 20)
    )

    # Execute search
    service_result = await handler.execute_service(
        service_class=AOPProjectSearchService,
        method_name="search",
        request=search_req
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code="SEARCH_ERROR"
        )

    # Transform results using the helper function
    items = service_result.data.get("items", [])
    transformed_items = transform_project_entities_to_response(items)

    return handler.success_response(
        data=transformed_items,
        message=service_result.message,
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total_count", 0),
                "total_pages": service_result.data.get("total_pages", 1),
                "has_next": service_result.data.get("has_next", False),
                "has_prev": service_result.data.get("has_prev", False)
            },
            "applied_filters": service_result.data.get("applied_filters", {}),
            "search_metadata": service_result.data.get("metadata", {})
        }
    )


# ============================================================================
# Get Search Metadata for AOP Projects
# ============================================================================
# TODO: UNUSED - Mark for deletion. No frontend calls to this metadata endpoint.
#       Project metadata is fetched via GET /metadata endpoint instead.
@router.get("/projects/search/metadata")
async def get_aop_project_search_metadata(
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get search metadata for AOP projects.

    Returns available filter options, field mappings, and statistics
    that can be used to build search interfaces.
    """

    handler = ServiceHandler(session, current_user)


    # Get metadata from search service
    search_service = AOPProjectSearchService(session)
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
# Projects with Budget (for Cross-Utilization)
# ============================================================================
@router.get(
    "/projects/with-budget",
    summary="Get projects with available budget",
    description="Get projects that have available budget > 0 for cross-utilization"
)
async def get_projects_with_budget(
    ctx: ResolvedContext = Depends(resolve_context),
    fiscal_year: int = Query(..., description="Fiscal year"),
    department_id: Optional[str] = Query(None, description="Department ID (optional - if not provided, fetches from all departments)"),
    min_available: float = Query(0.01, description="Minimum available budget"),
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> dict:
    """
    Get projects with available budget for cross-utilization.

    Uses path-based routing: /playbooks/{playbook_slug}/aop/projects/with-budget
    Playbook and workspace context automatically resolved from URL.

    Used by initiator when selecting sources for internal cross-util.
    If department_id is not provided, fetches projects from ALL departments (for SPG external cross-util).
    Only returns projects where available_budget > min_available.

    Returns:
        List of projects with budget details
    """
    handler = ServiceHandler(session, current_user)

    try:
        # Parse department_id if provided
        parsed_dept_id: Optional[UUID] = None
        if department_id:
            try:
                parsed_dept_id = UUID(department_id)
            except (ValueError, AttributeError) as e:
                return handler.error_response(
                    message=f"Invalid department_id format: {department_id}",
                    code="INVALID_DEPARTMENT_ID",
                    status_code=400
                )

        logger.info(
            f"Fetching projects with budget | "
            f"dept={parsed_dept_id or 'ALL'} | "
            f"fy={fiscal_year} | "
            f"min={min_available}"
        )

        # Use service layer with resolved context
        service_result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="get_projects_with_budget",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id,  # From resolved context
            department_id=parsed_dept_id,
            fiscal_year=fiscal_year,
            min_available=min_available
        )

        if not service_result.success:
            return handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "FETCH_ERROR"
            )

        projects_with_budget = service_result.data

        logger.info(f"Found {len(projects_with_budget)} project(s) with budget")

        return handler.success_response(
            data=projects_with_budget,
            message=f"Retrieved {len(projects_with_budget)} projects with available budget"
        )

    except Exception as e:
        logger.error(f"Failed to fetch projects with budget: {str(e)}", exc_info=True)
        return handler.error_response(
            message=f"Failed to fetch projects with budget: {str(e)}",
            code="FETCH_ERROR",
            status_code=500
        )


# ============================================================================
# Get AOP Project with Budget Summary & Linked Proposals
# ============================================================================
@router.get("/projects/{project_id}")
async def get_aop_project(
    project_id: UUID,
    include_years: bool = Query(True, description="Include year allocations"),
    include_linked_proposals: bool = Query(True, description="Include linked proposals"),
    include_budget_summary: bool = Query(True, description="Include budget summary"),
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get AOP project details with comprehensive budget and proposal information.
    
    Returns:
    - Project details with year allocations
    - Budget summary (Total, Approved, Pending, Available)
    - Linked proposals (using this project's budget)
    """

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_project_with_details",
        project_id=project_id,
        account_id=current_user.account_id,
        include_linked_proposals=include_linked_proposals,
        include_budget_summary=include_budget_summary
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"AOP Project {project_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "GET_ERROR"
            )

    return handler.success_response(
        data=service_result.data,
        message="AOP project retrieved successfully"
    )


# ============================================================================
# Create AOP Project
# ============================================================================
# TODO: UNUSED - Mark for deletion. Projects are only created via bulk upload (/upload endpoint).
#       No manual project creation flow in frontend.
@router.post("/projects")
async def create_aop_project(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.project.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a new AOP project with year allocations."""

    handler = ServiceHandler(session, current_user)


    # Validate input
    validated_data = AOPValidator.validate_create_project(request_data)

    # Execute service (ServiceHandler manages transactions)
    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="create_project",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        project_data=validated_data,
        user_id=current_user.id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
        )

    return handler.success_response(
        data=AOPMapper.to_project_response(service_result.data),
        message="AOP project created successfully",
        status_code=201
    )


# ============================================================================
# Update AOP Project
# ============================================================================
# TODO: UNUSED - Mark for deletion. No individual project updates in frontend.
#       Projects are managed via bulk upload/re-upload only.
@router.put("/projects/{project_id}")
async def update_aop_project(
    project_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.project.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update AOP project and year allocations."""

    handler = ServiceHandler(session, current_user)

    # Validate input
    validated_data = AOPValidator.validate_update_project(request_data)

    # Execute service (ServiceHandler manages transactions)
    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="update_project",
        project_id=project_id,
        account_id=current_user.account_id,
        update_data=validated_data,
        user_id=current_user.id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"AOP Project {project_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "UPDATE_ERROR"
            )

    return handler.success_response(
        data=AOPMapper.to_project_response(service_result.data),
        message="AOP project updated successfully"
    )


# ============================================================================
# Delete AOP Project
# ============================================================================
# TODO: UNUSED - Mark for deletion. No delete functionality in frontend for individual projects.
#       Projects are managed via bulk operations only.
@router.delete("/projects/{project_id}")
async def delete_aop_project(
    project_id: UUID,
    _: bool = Depends(PermissionChecker("capex.project.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Soft delete an AOP project."""

    handler = ServiceHandler(session, current_user)

    # Execute service (ServiceHandler manages transactions)
    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="delete_project",
        project_id=project_id,
        account_id=current_user.account_id,
        user_id=current_user.id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"AOP Project {project_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "DELETE_ERROR"
            )

    return handler.success_response(
        message="AOP project deleted successfully"
    )


# ============================================================================
# Upload AOP Projects
# ============================================================================
@router.post("/upload")
async def upload_aop_projects(
    ctx: ResolvedContext = Depends(resolve_context),
    file: UploadFile = File(..., description="Excel/CSV file with AOP projects"),
    fiscal_year: Optional[int] = Form(None, description="Fiscal year for the projects"),
    validate_only: bool = Form(False, description="Only validate without uploading"),
    version_note: Optional[str] = Form(None, description="Version note for this upload"),
    _: bool = Depends(PermissionChecker("capex.project.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Upload AOP projects from Excel/CSV file with validation and audit.

    URL: POST /playbooks/{playbook_slug}/aop/upload?workspace_slug={workspace_slug}

    PATH PARAMETERS:
    - playbook_slug: Playbook slug (e.g., 'capex') - auto-resolved to playbook_id

    QUERY PARAMETERS:
    - workspace_slug: Optional workspace slug - auto-resolved to workspace_id (None = account-level)

    FORM FIELDS:
    - file: Excel (.xlsx, .xls) or CSV file (required)
    - fiscal_year: Fiscal year for projects (optional)
    - validate_only: Set to true to only validate without saving (optional)
    - version_note: Note about this upload version (optional)

    The playbook and workspace slugs are automatically resolved to UUIDs by the
    resolve_context dependency with proper account scoping and validation.
    """

    handler = ServiceHandler(session, current_user)

    # Context is already resolved and validated by resolve_context dependency
    # ctx.playbook_id and ctx.workspace_id are ready to use!

    # Validate file format
    if not file.filename:
        handler.validation_error("File name is required", ["filename"])

    file_ext = file.filename.lower().split('.')[-1] if '.' in file.filename else ''
    if file_ext not in ['xlsx', 'xls', 'csv']:
        handler.validation_error(
            "Invalid file format. Only Excel (.xlsx, .xls) and CSV files are supported.",
            [f"Received: .{file_ext}"]
        )

    # Validate file size (10MB max)
    file_content = await file.read()
    file_size = len(file_content)
    if file_size > 10 * 1024 * 1024:
        handler.validation_error(
            f"File size exceeds 10MB limit. Size: {file_size / (1024*1024):.2f}MB",
            ["file_size"]
        )

    # Validate fiscal year if provided
    if fiscal_year:
        if fiscal_year < 2000 or fiscal_year > 3000:
            handler.validation_error(
                "Fiscal year must be between 2000 and 3000",
                [f"fiscal_year: {fiscal_year}"]
            )

    logger.info(f"=== AOP Upload Started ===")
    logger.info(f"User: {current_user.email} (ID: {current_user.id})")
    logger.info(f"Account: {current_user.account_id}")
    logger.info(f"Workspace: {ctx.workspace_id or 'account-level'}")
    logger.info(f"Playbook: {ctx.playbook_slug} (ID: {ctx.playbook_id})")
    logger.info(f"File: {file.filename} ({file_size} bytes)")

    if validate_only:
        # TODO: Implement validation-only mode
        return handler.success_response(
            data={"validated": True, "filename": file.filename},
            message="Validation mode not yet implemented"
        )

    # Process upload using service handler
    try:
        service_result = await handler.execute_service(
            service_class=AOPUploadService,
            method_name="upload_aop",
            file=file_content,
            filename=file.filename,
            account_id=current_user.account_id,
            user_id=current_user.id,
            fiscal_year=fiscal_year,
            version_note=version_note,
            workspace_id=ctx.workspace_id,  # From resolved context
            playbook_id=ctx.playbook_id      # From resolved context
        )

        # Check if service call was successful
        if not service_result.success:
            handler.error_response(
                message=service_result.message,
                code="UPLOAD_FAILED",
                status_code=400,
                details={"errors": service_result.errors} if service_result.errors else None
            )

        # Transform result using mapper
        upload_response = AOPMapper.to_upload_response(service_result.data)
    except Exception as e:
        logger.error(f"Upload failed: {str(e)}", exc_info=True)
        handler.error_response(
            message=f"Upload failed: {str(e)}",
            code="UPLOAD_ERROR",
            status_code=500
        )

    # Determine appropriate message based on results
    created = upload_response.get('projects_created', 0)
    updated = upload_response.get('projects_updated', 0)
    errors = upload_response.get('errors', [])

    if errors:
        message = f"Upload completed with {len(errors)} errors. Created: {created}, Updated: {updated}"
    elif created > 0 or updated > 0:
        message = f"Successfully processed upload. Created: {created}, Updated: {updated}"
    else:
        message = "Upload processed but no projects were created or updated"

    return handler.success_response(
        data=upload_response,
        message=message
    )


# ============================================================================
# Bulk Import AOP Projects
# ============================================================================
# TODO: UNUSED - Mark for deletion. Replaced by POST /upload endpoint which handles both validation and import.
#       This separate /import endpoint is not used by frontend.
@router.post("/import")
async def import_aop_projects(
    file: UploadFile = File(...),
    validate_only: bool = Form(False, description="Only validate without importing"),
    _: bool = Depends(PermissionChecker("capex.project.import")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Import AOP projects from Excel/CSV file."""

    handler = ServiceHandler(session, current_user)

    # Validate file
    if not file.filename.endswith(('.xlsx', '.csv')):
        handler.error_response(
            message="Invalid file format. Only Excel (.xlsx) and CSV files are supported.",
            code="INVALID_FILE_FORMAT",
            status_code=400
        )

    # Read file content
    file_content = await file.read()


    # Execute service (ServiceHandler manages transactions)
    if validate_only:
        service_result = await handler.execute_service(
            service_class=AOPUploadService,
            method_name="validate_import_file",
            file_content=file_content,
            filename=file.filename,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id
        )
    else:
        service_result = await handler.execute_service(
            service_class=AOPUploadService,
            method_name="import_projects_from_file",
            file_content=file_content,
            filename=file.filename,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            user_id=current_user.id
        )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "IMPORT_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Import completed successfully" if not validate_only else "Validation completed"
    )


# ============================================================================
# Export AOP Projects
# ============================================================================
# TODO: UNUSED - Mark for deletion. No export functionality implemented in frontend.
#       May be implemented later, but currently not in use.
@router.get("/export")
async def export_aop_projects(
    format: str = Query("xlsx", regex="^(xlsx|csv)$", description="Export format"),
    year: Optional[int] = Query(None, description="Filter by year"),
    status: Optional[str] = Query(None, description="Filter by status"),
    _: bool = Depends(PermissionChecker("capex.project.export")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> StreamingResponse:
    """Export AOP projects to Excel/CSV."""

    handler = ServiceHandler(session, current_user)


    service_result = await handler.execute_service(
        service_class=AOPUploadService,
        method_name="export_projects_to_file",
        format=format,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        year=year,
        status=status
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "EXPORT_ERROR",
            status_code=500
        )

    # Get file content and metadata
    file_content = service_result.data.get("content")
    filename = service_result.data.get("filename", f"aop_export.{format}")
    content_type = service_result.data.get("content_type",
                                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv")

    # Return as streaming response
    return StreamingResponse(
        io.BytesIO(file_content),
        media_type=content_type,
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )


# ============================================================================
# Get AOP Upload History
# ============================================================================
# TODO: UNUSED - Mark for deletion. Replaced by GET /uploads/search endpoint with better filtering.
#       This basic list endpoint without search capabilities is not used by frontend.
@router.get("/uploads")  # Alias for backward compatibility
async def get_upload_history(
    pagination: PaginationParams = Depends(),
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get history of AOP file uploads."""

    handler = ServiceHandler(session, current_user)


    service_result = await handler.execute_service(
        service_class=AOPUploadService,
        method_name="get_upload_history",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        limit=pagination.limit,
        offset=pagination.offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HISTORY_ERROR"
        )

    # Service returns 'history' not 'uploads' - transform entities to dicts using mapper
    history_entities = service_result.data.get("history", [])
    total = service_result.data.get("total", 0)

    # Transform entities using the service method
    search_service = AOPUploadHistorySearchService(session)
    user_lookup = await search_service._get_user_lookup(history_entities)
    history_records = await search_service._transform_entities_to_response(history_entities, user_lookup)

    return handler.success_response(
        data=history_records,
        message=f"Found {len(history_records)} upload records",
        meta={
            "pagination": PaginationMeta.from_request(
                page=pagination.page,
                page_size=pagination.page_size,
                total=total
            ).model_dump(),
            "filters_applied": {}
        }
    )


# ============================================================================
# Search Upload History (GET) - Query Parameters
# ============================================================================
@router.get("/uploads/search")
async def search_upload_history_get(
    ctx: ResolvedContext = Depends(resolve_context),
    # Text search
    search: Optional[str] = Query(None, description="Search in filename, notes"),
    # Date filters
    uploaded_after: Optional[datetime] = Query(None, description="Filter uploads after date"),
    uploaded_before: Optional[datetime] = Query(None, description="Filter uploads before date"),
    # Status filter
    status: Optional[str] = Query(None, description="Filter by status"),
    # Sorting
    sort_by: str = Query("uploaded_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    # Pagination
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    # Dependencies
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Search upload history with query parameters."""

    handler = ServiceHandler(session, current_user)

    # Build SearchRequest from query params
    from core_platform.services.base_search_service import SearchRequest

    filters = {}
    if status:
        filters["status"] = status
    if uploaded_after:
        filters["date_from"] = uploaded_after.isoformat()
    if uploaded_before:
        filters["date_to"] = uploaded_before.isoformat()

    search_req = SearchRequest(
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,  # Use resolved workspace_id from context (workspace scoping is sufficient)
        search_term=search or "",
        filters=filters,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size
    )

    # Execute search with formatting
    service_result = await handler.execute_service(
        service_class=AOPUploadHistorySearchService,
        method_name="search_formatted",
        request=search_req
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code="SEARCH_ERROR"
        )

    # Items are already transformed in service when return_formatted=True
    # But this endpoint might not have that, so get uploads directly
    transformed_items = service_result.data.get("uploads", [])

    return handler.success_response(
        data=transformed_items,
        message=service_result.message,
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total_count", 0),
                "total_pages": service_result.data.get("total_pages", 1),
                "has_next": service_result.data.get("has_next", False),
                "has_prev": service_result.data.get("has_prev", False)
            },
            "appliedFilters": service_result.data.get("applied_filters", {}),
            "searchMetadata": service_result.data.get("metadata", {})
        }
    )


# ============================================================================
# Search Upload History (POST) - Request Body
# ============================================================================
# TODO: UNUSED - Mark for deletion. Frontend uses GET /uploads/search with query params only.
#       This POST variant with request body is not called by any frontend code.
@router.post("/uploads/search")
async def search_upload_history(
    search_request: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search upload history with advanced filters and sorting.

    Request body example:
    {
        "search_term": "filename",
        "filters": {
            "status": "completed",
            "uploaded_after": "2024-01-01T00:00:00Z",
            "uploaded_before": "2024-12-31T23:59:59Z"
        },
        "sort_by": "uploaded_at",
        "sort_order": "desc",
        "page": 1,
        "page_size": 20
    }
    """

    handler = ServiceHandler(session, current_user)


    # Use service to build search request - no business logic in router
    search_req = AOPUploadHistorySearchService.build_search_request_from_body(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search_body=search_request
    )

    # Execute search with formatting
    service_result = await handler.execute_service(
        service_class=AOPUploadHistorySearchService,
        method_name="search_formatted",
        request=search_req
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code="SEARCH_ERROR"
        )

    # Items are already transformed in service when return_formatted=True
    transformed_items = service_result.data.get("uploads", [])

    # Return using the same format as list endpoint
    return handler.success_response(
        data=transformed_items,
        message=service_result.message,
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total_count", 0),
                "total_pages": service_result.data.get("total_pages", 1),
                "has_next": service_result.data.get("has_next", False),
                "has_prev": service_result.data.get("has_prev", False)
            },
            "appliedFilters": service_result.data.get("applied_filters", {}),
            "searchMetadata": service_result.data.get("metadata", {})
        }
    )



# ============================================================================
# Get Upload Search Metadata
# ============================================================================
# TODO: UNUSED - Mark for deletion. No frontend calls to upload search metadata.
#       Upload history search doesn't require separate metadata endpoint.
@router.get("/uploads/metadata")
async def get_upload_metadata(
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get metadata for upload search filters and options."""

    handler = ServiceHandler(session, current_user)


    service_result = await handler.execute_service(
        service_class=AOPUploadHistorySearchService,
        method_name="get_search_metadata",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code="METADATA_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Upload metadata retrieved successfully"
    )


# ============================================================================
# Get AOP Statistics
# ============================================================================
# TODO: UNUSED - Mark for deletion. No statistics/dashboard functionality in frontend yet.
#       May be implemented later, but currently not in use.
@router.get("/statistics")
async def get_aop_statistics(
    year: Optional[int] = Query(None, description="Filter by year"),
    _: bool = Depends(PermissionChecker("capex.project.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get AOP statistics and summary."""

    handler = ServiceHandler(session, current_user)


    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_project_statistics",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        year=year
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "STATS_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Statistics retrieved successfully"
    )

@router.get(
    "/metadata",
    summary="Get Project Metadata",
    description="Get comprehensive metadata for project filtering and display. Requires AOP read permission.",
    dependencies=[Depends(PermissionChecker("capex.project.read"))]
)
async def get_project_metadata(
    ctx: ResolvedContext = Depends(resolve_context),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get comprehensive metadata for project filtering including departments,
    statuses, types, natures, priorities, budget ranges, and summary statistics.

    Uses path-based routing: /playbooks/{playbook_slug}/aop/metadata
    Playbook and workspace context automatically resolved from URL.

    Args:
        ctx: Resolved context with playbook_id and workspace_id
        current_user: Current authenticated user
        session: Database session

    Returns:
        Project metadata with filter options and summary

    Raises:
        401: If not authenticated
        403: If no account associated
        404: If playbook not found
    """
    handler = ServiceHandler(session, current_user)

    # Use resolved context from path
    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_project_metadata",
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id  # From resolved context
    )

    # Handle service result
    if not service_result.success:
        logger.error(f"Failed to get project metadata: {service_result.message}")
        handler.error_response(
            message=service_result.message,
            code="METADATA_ERROR",
            status_code=500
        )

    # Extract and transform data from ServiceResult
    metadata = service_result.data

    # Return response using handler
    return handler.success_response(
        data={
            "departments": metadata.get("departments", []),
            "statuses": metadata.get("statuses", []),
            "types": metadata.get("types", []),
            "natures": metadata.get("natures", []),
            "priorities": metadata.get("priorities", []),
            "budget_range": metadata.get("budget_range", {"min": 0, "max": 0}),
            "fiscal_years": metadata.get("fiscal_years", []),
            "time_ranges": metadata.get("time_ranges", []),
            "summary": metadata.get("summary", {})
        },
        message="Project metadata retrieved successfully"
    )

# ============================================================================
# Bulk Update AOP Projects
# ============================================================================
# TODO: UNUSED - Mark for deletion. No bulk update functionality in frontend.
#       Projects are updated only via re-upload of entire AOP file.
@router.post("/bulk-update")
async def bulk_update_aop_projects(
    updates: List[Dict[str, Any]] = Body(...),
    _: bool = Depends(PermissionChecker("capex.project.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Bulk update multiple AOP projects."""

    handler = ServiceHandler(session, current_user)

    if not updates:
        handler.error_response(
            message="No updates provided",
            code="NO_UPDATES",
            status_code=400
        )

    if len(updates) > 100:
        handler.error_response(
            message="Maximum 100 projects can be updated at once",
            code="TOO_MANY_UPDATES",
            status_code=400
        )

    successful = []
    failed = []

    # Process updates (ServiceHandler manages transactions)
    for update_data in updates:
        project_id = update_data.get("project_id")
        if not project_id:
            failed.append({
                "project_id": None,
                "error": "project_id is required"
            })
            continue

        # Validate update data
        try:
            validated_data = AOPValidator.validate_update_project(update_data)
        except Exception as e:
            failed.append({
                "project_id": str(project_id),
                "error": str(e)
            })
            continue

        # Update project
        service_result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="update_project",
            project_id=project_id,
            account_id=current_user.account_id,
            update_data=validated_data,
            user_id=current_user.id
        )

        if service_result.success:
            successful.append({
                "project_id": str(project_id),
                "status": "updated"
            })
        else:
            failed.append({
                "project_id": str(project_id),
                "error": service_result.message
            })

    return handler.success_response(
        data={
            "successful": successful,
            "failed": failed,
            "total_successful": len(successful),
            "total_failed": len(failed)
        },
        message=f"Updated {len(successful)} projects successfully"
    )
