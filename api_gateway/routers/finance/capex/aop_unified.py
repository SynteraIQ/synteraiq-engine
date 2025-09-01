"""
AOP Router - Migrated to UnifiedHandler

Annual Operating Plan router with complete UnifiedHandler integration.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Query, Body, File, UploadFile, Form, Depends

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
from api_gateway.validators.finance.capex.aop import AOPValidator
from api_gateway.mappers.finance.capex.aop import AOPMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.finance.capex import AOPProjectService, AOPUploadService

router = APIRouter(prefix="/aop", tags=["AOP"])


# ============================================================================
# List AOP Projects
# ============================================================================
@router.get("")
async def list_aop_projects(
    search: Optional[str] = Query(None, description="Search term"),
    status: Optional[str] = Query(None, description="Filter by status"),
    year: Optional[int] = Query(None, description="Filter by year"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("aop.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """List AOP projects with pagination and filtering."""
    
    filters = {}
    if search:
        filters["search"] = search
    if status:
        filters["status"] = status
    if year:
        filters["year"] = year
    
    return await handler.paginate(
        operation=handler.service(AOPProjectService).list_projects,
        pagination=pagination,
        mapper=AOPMapper.to_project_list_item,
        workspace_id=handler.current_user.workspace_id,
        **filters
    )


# ============================================================================
# Get AOP Project
# ============================================================================
@router.get("/{project_id}")
async def get_aop_project(
    project_id: UUID,
    include_years: bool = Query(True, description="Include year allocations"),
    _: bool = Depends(PermissionChecker("aop.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get AOP project details with year allocations."""
    
    result = await handler.execute(
        operation=handler.service(AOPProjectService).get_project_with_years,
        operation_name="get_aop_project",
        with_cache=True,
        project_id=project_id,
        include_years=include_years
    )
    
    if not result:
        return handler.not_found("AOP Project", project_id)
    
    return AOPMapper.to_project_detail_dict(result)


# ============================================================================
# Create AOP Project
# ============================================================================
@router.post("")
async def create_aop_project(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("aop.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create a new AOP project with year allocations."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AOPValidator.validate_create_project
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(AOPProjectService).create_project_with_years,
        operation_name="create_aop_project",
        with_transaction=True,
        **validated_data
    )
    
    return handler.success(
        data=AOPMapper.to_project_detail_dict(result),
        message="AOP project created successfully"
    )


# ============================================================================
# Update AOP Project
# ============================================================================
@router.put("/{project_id}")
async def update_aop_project(
    project_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("aop.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update AOP project and year allocations."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AOPValidator.validate_update_project
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(AOPProjectService).update_project_with_years,
        operation_name="update_aop_project",
        with_transaction=True,
        project_id=project_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("AOP Project", project_id)
    
    return handler.success(
        data=AOPMapper.to_project_detail_dict(result),
        message="AOP project updated successfully"
    )


# ============================================================================
# Delete AOP Project
# ============================================================================
@router.delete("/{project_id}")
async def delete_aop_project(
    project_id: UUID,
    _: bool = Depends(PermissionChecker("aop.delete")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Soft delete an AOP project."""
    
    result = await handler.execute(
        operation=handler.service(AOPProjectService).delete_project,
        operation_name="delete_aop_project",
        with_transaction=True,
        project_id=project_id
    )
    
    if not result:
        return handler.not_found("AOP Project", project_id)
    
    return handler.success(
        message="AOP project deleted successfully"
    )


# ============================================================================
# Bulk Import AOP Projects
# ============================================================================
@router.post("/import")
async def import_aop_projects(
    file: UploadFile = File(...),
    validate_only: bool = Form(False, description="Only validate without importing"),
    _: bool = Depends(PermissionChecker("aop.import")),
    handler: UnifiedHandler = Depends(bulk_handler())
) -> Dict[str, Any]:
    """Import AOP projects from Excel/CSV file."""
    
    # Validate file
    if not file.filename.endswith(('.xlsx', '.csv')):
        return handler.error(
            "Invalid file format. Only Excel (.xlsx) and CSV files are supported.",
            "INVALID_FILE_FORMAT",
            400
        )
    
    # Read file content
    file_content = await file.read()
    
    result = await handler.execute(
        operation=handler.service(AOPUploadService).import_projects_from_file,
        operation_name="import_aop_projects",
        with_transaction=not validate_only,
        file_content=file_content,
        filename=file.filename,
        validate_only=validate_only,
        workspace_id=handler.current_user.workspace_id
    )
    
    return handler.success(
        data=result,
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
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Export AOP projects to Excel/CSV."""
    
    filters = {}
    if year:
        filters["year"] = year
    if status:
        filters["status"] = status
    
    result = await handler.execute(
        operation=handler.service(AOPUploadService).export_projects_to_file,
        operation_name="export_aop_projects",
        with_cache=True,
        format=format,
        workspace_id=handler.current_user.workspace_id,
        **filters
    )
    
    return handler.success(
        data={
            "download_url": result.get("download_url"),
            "filename": result.get("filename"),
            "expires_at": result.get("expires_at")
        },
        message="Export ready for download"
    )


# ============================================================================
# Upload History
# ============================================================================
@router.get("/uploads")
async def get_upload_history(
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("aop.read")),
    handler: UnifiedHandler = Depends(cached_handler(60))  # 1 minute cache
) -> Dict[str, Any]:
    """Get upload history with pagination."""
    
    return await handler.paginate(
        operation=handler.service(AOPUploadService).get_upload_history,
        pagination=pagination,
        mapper=AOPMapper.to_upload_history_item,
        workspace_id=handler.current_user.workspace_id
    )


# ============================================================================
# Get Upload Details
# ============================================================================
@router.get("/uploads/{upload_id}")
async def get_upload_details(
    upload_id: UUID,
    _: bool = Depends(PermissionChecker("aop.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get detailed information about a specific upload."""
    
    result = await handler.execute(
        operation=handler.service(AOPUploadService).get_upload_details,
        operation_name="get_upload_details",
        with_cache=True,
        upload_id=upload_id
    )
    
    if not result:
        return handler.not_found("Upload", upload_id)
    
    return AOPMapper.to_upload_detail_dict(result)


# ============================================================================
# Year Management
# ============================================================================
@router.get("/{project_id}/years")
async def get_project_years(
    project_id: UUID,
    _: bool = Depends(PermissionChecker("aop.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get year allocations for a project."""
    
    result = await handler.execute(
        operation=handler.service(AOPProjectService).get_project_years,
        operation_name="get_project_years",
        with_cache=True,
        project_id=project_id
    )
    
    if not result:
        return handler.not_found("AOP Project", project_id)
    
    return {
        "project_id": project_id,
        "years": [AOPMapper.to_year_dict(year) for year in result.get("years", [])],
        "total_allocation": result.get("total_allocation", 0)
    }


# ============================================================================
# Update Year Allocation
# ============================================================================
@router.put("/{project_id}/years/{year}")
async def update_year_allocation(
    project_id: UUID,
    year: int,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("aop.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update allocation for a specific year."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AOPValidator.validate_year_allocation
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(AOPProjectService).update_year_allocation,
        operation_name="update_year_allocation",
        with_transaction=True,
        project_id=project_id,
        year=year,
        **validated_data
    )
    
    return handler.success(
        data=AOPMapper.to_year_dict(result),
        message="Year allocation updated successfully"
    )


# ============================================================================
# Analytics
# ============================================================================
@router.get("/analytics/summary")
async def get_aop_analytics(
    year: Optional[int] = Query(None, description="Filter by year"),
    _: bool = Depends(PermissionChecker("aop.analytics")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get AOP analytics summary."""
    
    result = await handler.execute(
        operation=handler.service(AOPProjectService).get_analytics_summary,
        operation_name="get_aop_analytics",
        with_cache=True,
        workspace_id=handler.current_user.workspace_id,
        year=year
    )
    
    return handler.success(
        data=result,
        message="Analytics retrieved successfully"
    )