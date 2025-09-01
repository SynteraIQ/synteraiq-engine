"""
AOP Router - Migrated to ServiceHandler

Annual Operating Plan router with ServiceHandler integration.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Query, Body, File, UploadFile, Form, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
import io

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user, get_user_default_workspace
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
from core_platform.utils.logging import get_logger

from core_platform.services.finance.capex import AOPProjectService, AOPUploadService

logger = get_logger(__name__)

router = APIRouter(prefix="/aop", tags=["AOP"])


# ============================================================================
# List AOP Projects
# ============================================================================
@router.get("/projects")
async def list_aop_projects(
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    status: Optional[str] = Query(None, description="Filter by status"),
    year: Optional[int] = Query(None, description="Filter by year"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("aop.read"))
) -> Dict[str, Any]:
    """List AOP projects with pagination and filtering."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="list_projects",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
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

    # Transform items using the correct mapper method
    items = []
    for project in service_result.data.get("items", []):
        items.append(AOPMapper.to_project_dict(project))

    total = service_result.data.get("total", 0)

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} AOP projects",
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
# Get AOP Project
# ============================================================================
@router.get("/projects/{project_id}")
async def get_aop_project(
    project_id: UUID,
    include_years: bool = Query(True, description="Include year allocations"),
    _: bool = Depends(PermissionChecker("aop.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get AOP project details with year allocations."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_project",
        project_id=project_id,
        account_id=current_user.account_id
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
        data=AOPMapper.to_project_detail_dict(service_result.data),
        message="AOP project retrieved successfully"
    )


# ============================================================================
# Create AOP Project
# ============================================================================
@router.post("/projects")
async def create_aop_project(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("aop.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a new AOP project with year allocations."""

    handler = ServiceHandler(session, current_user)

    # Validate input
    validated_data = AOPValidator.validate_create_project(request_data)

    # Execute with transaction
    async with session.begin():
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
        data=AOPMapper.to_project_detail_dict(service_result.data),
        message="AOP project created successfully",
        status_code=201
    )


# ============================================================================
# Update AOP Project
# ============================================================================
@router.put("/projects/{project_id}")
async def update_aop_project(
    project_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("aop.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update AOP project and year allocations."""

    handler = ServiceHandler(session, current_user)

    # Validate input
    validated_data = AOPValidator.validate_update_project(request_data)

    # Execute with transaction
    async with session.begin():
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
        data=AOPMapper.to_project_detail_dict(service_result.data),
        message="AOP project updated successfully"
    )


# ============================================================================
# Delete AOP Project
# ============================================================================
@router.delete("/projects/{project_id}")
async def delete_aop_project(
    project_id: UUID,
    _: bool = Depends(PermissionChecker("aop.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Soft delete an AOP project."""

    handler = ServiceHandler(session, current_user)

    # Execute with transaction
    async with session.begin():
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
    file: UploadFile = File(...),
    fiscal_year: Optional[int] = Form(None, description="Fiscal year for the projects"),
    validate_only: bool = Form(False, description="Only validate without uploading"),
    version_note: Optional[str] = Form(None, description="Version note for this upload"),
    _: bool = Depends(PermissionChecker("aop.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Upload AOP projects from Excel/CSV file with validation and audit."""
    
    handler = ServiceHandler(session, current_user)
    
    # Get user's default workspace
    workspace_id = await get_user_default_workspace(current_user, session)
    if not workspace_id:
        handler.error_response(
            message="User has no workspace access",
            code="NO_WORKSPACE",
            status_code=400
        )
    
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
    logger.info(f"Workspace: {workspace_id}")
    logger.info(f"File: {file.filename} ({file_size} bytes)")
    
    if validate_only:
        # TODO: Implement validation-only mode
        return handler.success_response(
            data={"validated": True, "filename": file.filename},
            message="Validation mode not yet implemented"
        )
    
    # Process upload using service
    try:
        service = AOPUploadService(session)
        service_result = await service.upload_aop(
            file=file_content,
            filename=file.filename,
            account_id=current_user.account_id,
            user_id=current_user.id,
            fiscal_year=fiscal_year,
            version_note=version_note,
            workspace_id=workspace_id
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
@router.post("/import")
async def import_aop_projects(
    file: UploadFile = File(...),
    validate_only: bool = Form(False, description="Only validate without importing"),
    _: bool = Depends(PermissionChecker("aop.import")),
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

    # Execute with transaction if not validate_only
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
        async with session.begin():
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
@router.get("/export")
async def export_aop_projects(
    format: str = Query("xlsx", regex="^(xlsx|csv)$", description="Export format"),
    year: Optional[int] = Query(None, description="Filter by year"),
    status: Optional[str] = Query(None, description="Filter by status"),
    _: bool = Depends(PermissionChecker("aop.export")),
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
        raise HTTPException(
            status_code=500,
            detail={
                "message": service_result.message,
                "code": service_result.errors[0] if service_result.errors else "EXPORT_ERROR"
            }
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
@router.get("/upload-history")  # Alias for backward compatibility
async def get_upload_history(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("aop.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get history of AOP file uploads."""

    handler = ServiceHandler(session, current_user)

    # Calculate offset
    offset = (page - 1) * page_size

    service_result = await handler.execute_service(
        service_class=AOPUploadService,
        method_name="get_upload_history",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        limit=page_size,
        offset=offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HISTORY_ERROR"
        )

    # Service returns 'history' not 'uploads' - transform entities to dicts using mapper
    history_entities = service_result.data.get("history", [])
    total = service_result.data.get("total", 0)
    total_pages = service_result.data.get("total_pages", 1)
    
    # Transform entities to response dicts using mapper
    history_records = []
    for entity in history_entities:
        # Convert entity to response using mapper
        response_obj = AOPMapper.to_upload_history_response(entity)
        # Convert Pydantic model to dict for API response
        history_records.append(response_obj.model_dump())

    return handler.success_response(
        data=history_records,
        message=f"Found {len(history_records)} upload records",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        }
    )


# ============================================================================
# Get AOP Statistics
# ============================================================================
@router.get("/statistics")
async def get_aop_statistics(
    year: Optional[int] = Query(None, description="Filter by year"),
    _: bool = Depends(PermissionChecker("aop.read")),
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
    response_model=AOPProjectMetadataResponse,
    summary="Get Project Metadata",
    description="Get comprehensive metadata for project filtering and display. Requires AOP read permission.",
    dependencies=[Depends(PermissionChecker("aop.read"))]
)
async def get_project_metadata(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> AOPProjectMetadataResponse:
    """
    Get comprehensive metadata for project filtering including departments,
    statuses, types, natures, priorities, budget ranges, and summary statistics.

    Args:
        current_user: Current authenticated user
        session: Database session

    Returns:
        Project metadata with filter options and summary

    Raises:
        401: If not authenticated
        403: If no account associated
    """
    # Get user's default workspace
    workspace_id = await get_user_default_workspace(current_user, session)
    if not workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no workspace access"
        )

    # Initialize service
    service = AOPProjectService(session)

    # Call service method to get metadata (all business logic is in the service)
    result = await service.get_project_metadata(
        account_id=current_user.account_id,
        workspace_id=workspace_id
    )

    # Handle service result
    if not result.success:
        logger.error(f"Failed to get project metadata: {result.message}")
        raise HTTPException(
            status_code=500,
            detail={
                "message": result.message,
                "errors": result.errors
            }
        )

    # Extract data from ServiceResult
    metadata = result.data

    # Return response using the contract model
    return AOPProjectMetadataResponse(
        departments=metadata.get("departments", []),
        statuses=metadata.get("statuses", []),
        types=metadata.get("types", []),
        natures=metadata.get("natures", []),
        priorities=metadata.get("priorities", []),
        budget_range=metadata.get("budget_range", {"min": 0, "max": 0}),
        fiscal_years=metadata.get("fiscal_years", []),
        time_ranges=metadata.get("time_ranges", []),
        summary=metadata.get("summary", {})
    )

# ============================================================================
# Bulk Update AOP Projects
# ============================================================================
@router.post("/bulk-update")
async def bulk_update_aop_projects(
    updates: List[Dict[str, Any]] = Body(...),
    _: bool = Depends(PermissionChecker("aop.update")),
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

    # Process updates with transaction
    async with session.begin():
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


