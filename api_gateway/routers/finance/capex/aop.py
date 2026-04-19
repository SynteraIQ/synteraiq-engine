"""
AOP Router - Streamlined

Annual Operating Plan router with only essential endpoints.
All operations delegate to service layer following clean architecture.

Endpoints:
1. GET /projects - List/search projects with filters
2. GET /projects/{id} - Get project details with budget summary
3. POST /upload - Upload AOP Excel file
4. GET /uploads - View upload history
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from fastapi import APIRouter, Query, File, UploadFile, Form, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.context_resolver import ResolvedContext, resolve_context
from api_gateway.contracts.v1.finance.capex.aop import CreateAOPProjectRequest, UpdateAOPProjectRequest
from core_platform.db.async_session import get_async_session
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.services.finance.capex import AOPProjectService, AOPUploadService
from core_platform.repositories.playbook_repository import PlaybookRepository
from core_platform.repositories.finance.capex.aop.aop_project import AOPProjectRepository
from core_platform.utils.logging import get_logger
from api_gateway.dependencies.department_access import resolve_department_access
from core_platform.services.core.user_context_service import UserContextService
from core_platform.utils.fiscal_year import get_current_fiscal_year
from api_gateway.utils.pagination_helper import build_paginated_response

logger = get_logger(__name__)

router = APIRouter(prefix="/playbooks/{playbook_slug}/aop", tags=["AOP"])


# ============================================================================
# Projects
# ============================================================================

@router.post("/projects")
async def create_project(
    playbook_slug: str,
    body: CreateAOPProjectRequest,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.project.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new AOP project with year allocations.

    Request body matches CreateAOPProjectRequest (name, department_id, years, budget_type, etc.).
    Project number is auto-generated. Year allocations are passed as `years`; service expects `year_allocations` (converted here).
    """
    handler = ServiceHandler(session, current_user)
    try:
        project_data = body.model_dump()
        years = project_data.pop("years", [])
        project_data["year_allocations"] = [y.model_dump() if hasattr(y, "model_dump") else y for y in years]
        project_data["budget_type"] = body.budget_type
        result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="create_project",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id,
            project_data=project_data,
            user_id=current_user.id,
            playbook_id=ctx.playbook_id,
        )
        if not result.success:
            return handler.error_response(message=result.message or "Failed to create project", code="CREATE_FAILED", status_code=400)
        project = result.data
        return handler.success_response(
            data={"project_id": str(project.id), "project_no": project.project_no},
            message=result.message or "Project created successfully",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create project error: {e}", exc_info=True)
        return handler.error_response(
            message=str(e) if str(e) else "Failed to create project",
            code="CREATE_FAILED",
            status_code=500,
        )


@router.get("/projects")
@router.get("/projects/search")  # Alias for backward compatibility
async def list_projects(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    # Filters
    fiscal_year: Optional[int] = Query(None, description="Filter by fiscal year"),
    default_to_current_fy: bool = Query(False, description="Auto-filter to current fiscal year if fiscal_year not provided (for proposal form dropdown)"),
    unbudgeted_only: bool = Query(False, description="When true, only return projects with budget_type=unbudgeted (for proposal form when category is Unbudgeted)"),
    exclude_zero_planned: bool = Query(False, description="When true, exclude projects with planned=0 for the fiscal year (e.g. for proposal dropdown)"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    status: Optional[str] = Query(None, description="Filter by status"),
    type: Optional[str] = Query(None, description="Filter by project type"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    # Search
    search_term: Optional[str] = Query(None, description="Search in name, project_no, description"),
    # Pagination
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=1000, description="Items per page (max 1000 for export)"),
    # Sorting (default: created_at ASC for insertion order matching spreadsheet)
    sort_by: Optional[str] = Query("created_at", description="Sort field (created_at, updated_at, name, project_no, status, type, priority, fiscal_year)"),
    sort_order: Optional[str] = Query("asc", description="Sort order: asc, desc"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List AOP projects with filters, search, and pagination.

    Combines list and search functionality in one endpoint.

    When default_to_current_fy=true:
    - Auto-applies current fiscal year filter (Indian FY: April-March)
    - Response includes year-specific budget fields (fiscal_year_planned, fiscal_year_available)
    - Use this for proposal form dropdown to show only current FY projects with year-specific budget
    """
    handler = ServiceHandler(session, current_user)

    try:
        # Calculate effective fiscal year
        # When default_to_current_fy=True, use current FY if not explicitly provided
        effective_fiscal_year = fiscal_year
        if default_to_current_fy and fiscal_year is None:
            effective_fiscal_year = get_current_fiscal_year()
        if unbudgeted_only and effective_fiscal_year is None:
            effective_fiscal_year = get_current_fiscal_year()

        # Enforce department access: admin sees all; non-admin restricted to their memberships
        effective_dept_id, effective_dept_ids = await resolve_department_access(
            session, current_user.id, department_id
        )

        logger.info(
            f"Listing AOP projects\n"
            f"  Playbook: {playbook_slug}\n"
            f"  Filters: fiscal_year={effective_fiscal_year} (default_to_current={default_to_current_fy}), dept={effective_dept_id or effective_dept_ids}, status={status}\n"
            f"  Search: '{search_term}'\n"
            f"  Page: {page}/{page_size}"
        )

        # Calculate offset from page
        offset = (page - 1) * page_size

        result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="list_projects",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id,
            playbook_id=ctx.playbook_id,
            search=search_term,
            department_id=effective_dept_id,
            department_ids=effective_dept_ids,
            status=status,
            project_type=type,
            priority=priority,
            fiscal_year=effective_fiscal_year,
            unbudgeted_only=unbudgeted_only,
            exclude_zero_planned=exclude_zero_planned,
            limit=page_size,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order
        )

        if not result.success:
            logger.warning(f"AOP project search failed: {result.message}")
            return handler.error_response(
                message=result.message,
                code="SEARCH_FAILED"
            )

        # Transform entities to API response format (ROUTER LAYER responsibility)
        from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper

        projects = result.data.get('items', [])
        transformed_items = []

        for project in projects:
            # Pass fiscal_year_filter to mapper to populate year-specific budget fields
            response_obj = AOPMapper.to_project_response(project, fiscal_year_filter=effective_fiscal_year)
            project_dict = response_obj.model_dump()

            # Remove base response fields
            for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
                project_dict.pop(field, None)

            transformed_items.append(project_dict)

        # Get total from service result
        total = result.data.get('total', 0)

        logger.info(f"✅ Retrieved {len(transformed_items)} AOP projects (page {page})")

        return build_paginated_response(
            handler=handler,
            data=transformed_items,
            message=f"Retrieved {len(transformed_items)} projects",
            page=page,
            page_size=page_size,
            total=total,
            filters_applied={
                "fiscal_year": effective_fiscal_year,
                "default_to_current_fy": default_to_current_fy,
                "department_id": str(department_id) if department_id else None,
                "status": status,
                "search_term": search_term
            }
        )

    except Exception as e:
        logger.error(f"Unexpected error listing AOP projects: {str(e)}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred while fetching projects",
            code="INTERNAL_ERROR"
        )


@router.get("/projects/insights")
async def get_project_insights(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    # Filters (same as list endpoint)
    department: Optional[str] = Query(None, description="Legacy: department UUID string or unused name"),
    department_id: Optional[UUID] = Query(None, description="Filter by department UUID"),
    department_ids: Optional[List[UUID]] = Query(
        None,
        description="Filter by multiple department UUIDs (repeat query param)",
    ),
    status: Optional[str] = Query(None, description="Filter by status"),
    fiscal_year: Optional[int] = Query(
        None,
        description="When set, aggregate only this fiscal year's AOP year rows per project",
    ),
    exclude_draft: bool = Query(
        False,
        description="When true, exclude draft projects from totals (dashboard Planned AOP strip)",
    ),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get aggregated project insights.

    Returns:
    - Total budget, actuals, balance (with display values)
    - Department breakdown (with display values)
    - Status breakdown (with display values)

    Router is thin - service does calculations, mapper does formatting.
    """
    handler = ServiceHandler(session, current_user)

    try:
        # Treat legacy `department` as a UUID filter when `department_id` is not set (same as search).
        requested_department_id = department_id
        if requested_department_id is None and department:
            try:
                requested_department_id = UUID(str(department))
            except (ValueError, TypeError):
                pass

        # Enforce department access: admin sees all; non-admin restricted to their memberships.
        # If the frontend also passes department_ids, intersect with membership-scoped ids.
        effective_dept_id, effective_dept_ids = await resolve_department_access(
            session, current_user.id, requested_department_id
        )
        # Merge frontend-supplied department_ids with access-scoped ids
        if department_ids and effective_dept_ids is not None:
            allowed = set(effective_dept_ids)
            effective_dept_ids = [d for d in department_ids if d in allowed]
        elif department_ids and effective_dept_ids is None:
            # Admin: honour the explicit frontend filter as-is
            effective_dept_ids = list(department_ids)

        logger.info(f"Getting project insights for playbook: {playbook_slug}, dept={effective_dept_id or effective_dept_ids}")

        # Service calculates aggregates (business logic)
        result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="get_insights",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id,
            playbook_id=ctx.playbook_id,
            department_filter=department,
            department_id=effective_dept_id,
            department_ids=effective_dept_ids,
            status_filter=status,
            fiscal_year_filter=fiscal_year,
            exclude_draft=exclude_draft,
        )

        if not result.success:
            logger.warning(f"Failed to get insights: {result.message}")
            return handler.error_response(
                message=result.message,
                code="INSIGHTS_ERROR"
            )

        # Mapper formats with _display fields (presentation logic)
        from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper
        insights = AOPMapper.to_insights_response(result.data)

        logger.info(f"✅ Generated insights: {insights['total_projects']} projects, {insights['total_budget_display']}")

        return handler.success_response(
            data=insights,
            message=f"Insights for {insights['total_projects']} projects"
        )

    except Exception as e:
        logger.error(f"Unexpected error getting insights: {str(e)}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred while calculating insights",
            code="INTERNAL_ERROR"
        )


@router.get("/projects/export")
async def export_projects(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    # Filters (same as list endpoint)
    fiscal_year: Optional[int] = Query(None, description="Filter by fiscal year"),
    default_to_current_fy: bool = Query(
        False,
        description="When true and fiscal_year omitted, use current FY (match projects list)",
    ),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    status: Optional[str] = Query(None, description="Filter by status"),
    type: Optional[str] = Query(None, description="Filter by project type"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    # Search
    search_term: Optional[str] = Query(None, description="Search in name, project_no, description"),
    # Sorting
    sort_by: Optional[str] = Query("created_at", description="Sort field"),
    sort_order: Optional[str] = Query("asc", description="Sort order: asc, desc"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> StreamingResponse:
    """
    Export AOP projects to Excel.

    Exports ALL matching projects (no pagination limit) with dynamic fiscal year columns.
    Uses the same fiscal-year and department scoping as GET /projects/search.
    """
    from fastapi.responses import JSONResponse
    from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper
    from core_platform.services.finance.capex.aop.aop_export_service import AOPExportService

    handler = ServiceHandler(session, current_user)

    try:
        effective_fiscal_year = fiscal_year
        if default_to_current_fy and fiscal_year is None:
            effective_fiscal_year = get_current_fiscal_year()

        effective_dept_id, effective_dept_ids = await resolve_department_access(
            session, current_user.id, department_id
        )

        logger.info(
            f"Exporting AOP projects: playbook={playbook_slug}, search={search_term}, "
            f"fiscal_year={effective_fiscal_year} (default_to_current_fy={default_to_current_fy})"
        )

        result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="list_projects",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id,
            playbook_id=ctx.playbook_id,
            search=search_term,
            department_id=effective_dept_id,
            department_ids=effective_dept_ids,
            status=status,
            project_type=type,
            priority=priority,
            fiscal_year=effective_fiscal_year,
            limit=10000,
            offset=0,
            sort_by=sort_by,
            sort_order=sort_order
        )

        if not result.success:
            return JSONResponse(status_code=400, content={"success": False, "message": result.message})

        projects = result.data.get('items', [])
        if not projects:
            return JSONResponse(status_code=400, content={"success": False, "message": "No projects to export"})

        # Transform entities via mapper (pass fiscal_year for year-specific budget fields)
        transformed = [
            AOPMapper.to_project_response(p, fiscal_year_filter=effective_fiscal_year).model_dump()
            for p in projects
        ]

        # Generate Excel via service
        output = AOPExportService.generate_excel(transformed)
        filename = AOPExportService.get_export_filename()

        logger.info(f"✅ Exported {len(transformed)} projects to {filename}")

        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    except Exception as e:
        logger.error(f"Export error: {str(e)}", exc_info=True)
        return JSONResponse(status_code=500, content={"success": False, "message": "Export failed"})


@router.get("/projects/{project_id}")
async def get_project_details(
    playbook_slug: str,
    project_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    include_budget_summary: bool = Query(True, description="Include budget summary"),
    include_linked_proposals: bool = Query(True, description="Include linked proposals"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get complete project details.

    Includes:
    - All 21 Excel fields
    - Budget summary (Total, Approved, Pending, Available)
    - Linked proposals (primary + cross-util)
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(f"Fetching AOP project details: {project_id}")

        user_ctx = UserContextService(session)
        restrict_to_department_ids = await user_ctx.get_user_accessible_departments(current_user.id)

        result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="get_project_with_details",
            project_id=project_id,
            account_id=current_user.account_id,
            include_budget_summary=include_budget_summary,
            include_linked_proposals=include_linked_proposals,
            playbook_id=ctx.playbook_id,
            workspace_id=ctx.workspace_id,
            restrict_to_department_ids=restrict_to_department_ids,
        )

        if not result.success:
            logger.warning(f"Project not found: {project_id}")
            return handler.error_response(
                message=result.message,
                code="PROJECT_NOT_FOUND",
                status_code=404
            )

        logger.info(f"✅ Retrieved project details for {project_id}")

        return handler.success_response(
            data=result.data,
            message="Project details retrieved successfully"
        )

    except Exception as e:
        logger.error(f"Unexpected error fetching project {project_id}: {str(e)}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred while fetching project details",
            code="INTERNAL_ERROR"
        )


@router.put("/projects/{project_id}")
async def update_project(
    playbook_slug: str,
    project_id: UUID,
    body: UpdateAOPProjectRequest,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.project.update")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> Dict[str, Any]:
    """
    Update an AOP project (partial update). Supports metadata fields and year allocations.

    Year rows use hybrid strategy by default: update matching fiscal years, add new years,
    preserve years not included in the payload.
    """
    handler = ServiceHandler(session, current_user)
    try:
        proj_repo = AOPProjectRepository(session)
        existing = await proj_repo.find_by_id(project_id, current_user.account_id)
        if not existing or existing.playbook_id != ctx.playbook_id:
            return handler.error_response(
                message="Project not found for this playbook",
                code="PROJECT_NOT_FOUND",
                status_code=404,
            )

        update_data = body.model_dump(exclude_none=True)
        if not update_data:
            return handler.error_response(
                message="No fields provided to update",
                code="VALIDATION_ERROR",
                status_code=400,
            )
        # Normalize nested years to plain dicts for the service layer
        if "years" in update_data and update_data["years"]:
            update_data["years"] = [
                y if isinstance(y, dict) else dict(y) for y in update_data["years"]
            ]

        result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="update_project",
            project_id=project_id,
            account_id=current_user.account_id,
            update_data=update_data,
            user_id=current_user.id,
            update_strategy="hybrid",
        )
        if not result.success:
            status = 404 if "not found" in (result.message or "").lower() else 400
            return handler.error_response(
                message=result.message or "Update failed",
                code="UPDATE_FAILED",
                status_code=status,
            )
        project = result.data
        return handler.success_response(
            data={"project_id": str(project.id)},
            message=result.message or "Project updated successfully",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update project error: {e}", exc_info=True)
        return handler.error_response(
            message=str(e) if str(e) else "Failed to update project",
            code="UPDATE_FAILED",
            status_code=500,
        )


# ============================================================================
# Upload
# ============================================================================

@router.post("/upload")
async def upload_aop_file(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    file: UploadFile = File(..., description="AOP Excel file"),
    fiscal_year: Optional[int] = Form(None, description="Fiscal year override"),
    version_note: Optional[str] = Form(None, description="Version notes"),
    update_mode: Optional[str] = Form("incremental", description="Update strategy: incremental (preserve existing years), replace (delete all, replace), hybrid (update existing + add new, preserve others)"),
    _: bool = Depends(PermissionChecker("capex.project.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Upload AOP Excel file.

    Process:
    1. Parse Excel file
    2. Validate data
    3. Create/update projects in batches
    4. Auto-create budget allocations
    5. Return upload summary

    File Format: Excel with columns mapped in aop_column_mapping.json

    Update Mode:
    - incremental (default): Only add/update years in upload (preserve existing years not in file)
    - replace: Delete all existing years, replace with years from upload file
    - hybrid: Update existing years + add new ones, preserve others not in upload
    """
    handler = ServiceHandler(session, current_user)

    # Validate and sanitize currency_unit
    ALLOWED_CURRENCY_UNITS = ('lakhs', 'crores', 'absolute', 'millions')
    currency_unit = getattr(current_user, 'currency_unit', 'lakhs')

    if not currency_unit or currency_unit not in ALLOWED_CURRENCY_UNITS:
        logger.warning(
            f"Invalid or missing currency_unit '{currency_unit}' for user {current_user.email}, "
            f"defaulting to 'lakhs'. Allowed values: {ALLOWED_CURRENCY_UNITS}"
        )
        currency_unit = 'lakhs'

    # Validate update_mode
    ALLOWED_UPDATE_MODES = ('incremental', 'replace', 'hybrid')
    if update_mode not in ALLOWED_UPDATE_MODES:
        logger.warning(
            f"Invalid update_mode '{update_mode}', defaulting to 'incremental'. "
            f"Allowed values: {ALLOWED_UPDATE_MODES}"
        )
        update_mode = 'incremental'

    logger.info(
        f"AOP Upload initiated\n"
        f"  File: {file.filename}\n"
        f"  User: {current_user.email}\n"
        f"  Playbook: {playbook_slug}\n"
        f"  Fiscal Year: {fiscal_year or 'from file'}\n"
        f"  Currency Unit: {currency_unit}\n"
        f"  Update Mode: {update_mode}"
    )

    try:
        # Read file content
        file_content = await file.read()

        # Get playbook_id from slug
        playbook_repo = PlaybookRepository(session)
        playbook = await playbook_repo.get_by_slug(playbook_slug, current_user.account_id)

        if not playbook:
            logger.warning(f"Playbook not found: {playbook_slug}")
            return handler.error_response(
                message=f"Playbook '{playbook_slug}' not found",
                code="PLAYBOOK_NOT_FOUND",
                status_code=404
            )

        # Process upload with validated currency_unit and update_mode
        result = await handler.execute_service(
            service_class=AOPUploadService,
            method_name="upload_aop",
            file=file_content,
            filename=file.filename,
            account_id=current_user.account_id,
            user_id=current_user.id,
            playbook_id=playbook.id,
            fiscal_year=fiscal_year,
            version_note=version_note,
            workspace_id=ctx.workspace_id,
            currency_unit=currency_unit,  # Validated currency unit from account settings
            update_mode=update_mode  # Update strategy for existing projects
        )

        if not result.success:
            logger.error(f"AOP upload failed: {result.message}")
            return handler.error_response(
                message=result.message,
                code="UPLOAD_FAILED"
            )

        upload_data = result.data

        logger.info(
            f"✅ AOP Upload completed successfully\n"
            f"  Created: {upload_data.get('projects_created', 0)}\n"
            f"  Updated: {upload_data.get('projects_updated', 0)}\n"
            f"  Skipped: {upload_data.get('projects_skipped', 0)}\n"
            f"  Status: {upload_data.get('status', 'unknown')}"
        )

        return handler.success_response(
            data=upload_data,
            message="AOP upload completed successfully"
        )

    except Exception as e:
        logger.error(f"Unexpected error during AOP upload: {str(e)}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred during upload",
            code="INTERNAL_ERROR"
        )


@router.get("/metadata")
async def get_metadata(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get metadata for filtering and displaying projects.

    Returns:
    - Departments (names)
    - Statuses (with counts)
    - Types (with counts)
    - Natures (with counts)
    - Priorities (with counts)
    - Budget range (min/max)
    - Fiscal years
    - Summary statistics
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(f"Fetching project metadata for playbook: {playbook_slug}")

        result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="get_metadata",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id
        )

        if not result.success:
            logger.warning(f"Failed to get metadata: {result.message}")
            return handler.error_response(
                message=result.message,
                code="METADATA_ERROR"
            )

        metadata = result.data

        logger.info(
            f"✅ Retrieved metadata: {len(metadata.get('departments', []))} departments, "
            f"{len(metadata.get('statuses', []))} statuses, "
            f"{len(metadata.get('types', []))} types"
        )

        return handler.success_response(
            data=metadata,
            message="Metadata retrieved successfully"
        )

    except Exception as e:
        logger.error(f"Unexpected error fetching metadata: {str(e)}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred while fetching metadata",
            code="INTERNAL_ERROR"
        )


@router.get("/uploads")
@router.get("/uploads/search")  # Alias for backward compatibility
async def list_upload_history(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    # Filters
    fiscal_year: Optional[int] = Query(None, description="Filter by fiscal year"),
    status: Optional[str] = Query(None, description="Filter by status"),
    # Pagination
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=1000, description="Items per page (max 1000 for export)"),
    # Sorting (for search endpoint)
    sort_by: Optional[str] = Query("uploaded_at", description="Sort field"),
    sort_order: Optional[str] = Query("desc", description="Sort order"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get AOP upload history with filters.

    Returns chronological list of all uploads with:
    - File information
    - Processing statistics
    - Success/failure status
    - Error details
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(
            f"Fetching upload history\n"
            f"  Playbook: {playbook_slug}\n"
            f"  Fiscal Year: {fiscal_year}\n"
            f"  Status: {status}\n"
            f"  Page: {page}/{page_size}"
        )

        result = await handler.execute_service(
            service_class=AOPUploadService,
            method_name="search_upload_history",
            account_id=current_user.account_id,
            workspace_id=ctx.workspace_id,
            fiscal_year=fiscal_year,
            status=status,
            sort_by=sort_by or "uploaded_at",
            sort_order=sort_order or "desc",
            page=page,
            page_size=page_size
        )

        if not result.success:
            logger.warning(f"Upload history search failed: {result.message}")
            return handler.error_response(
                message=result.message,
                code="SEARCH_FAILED"
            )

        # Get pagination info
        items = result.data.get('items', [])
        total = result.data.get('total', 0)

        logger.info(f"✅ Retrieved {len(items)} upload records (page {page})")

        return build_paginated_response(
            handler=handler,
            data=items,
            message=f"Retrieved {len(items)} uploads",
            page=page,
            page_size=page_size,
            total=total,
            filters_applied={
                "fiscal_year": fiscal_year,
                "status": status
            }
        )

    except Exception as e:
        logger.error(f"Unexpected error fetching upload history: {str(e)}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred while fetching upload history",
            code="INTERNAL_ERROR"
        )


# ============================================================================
# End of AOP Router
# ============================================================================
# Total: 4 endpoints, ~290 lines
# Removed: 15 endpoints (search metadata, manual CRUD, bulk ops, etc.)
# Moved: 1 endpoint (with-budget → budget router)
# ============================================================================

