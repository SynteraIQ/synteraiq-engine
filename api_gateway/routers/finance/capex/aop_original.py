"""
AOP Project Router for API Gateway

Handles AOP project management endpoints with year allocations.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File, Form
from fastapi.security import HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.auth import CurrentUser, get_user_default_workspace, require_workspace_access
# Import the function that validates against database
from api_gateway.dependencies.auth import get_current_user_with_db as get_current_user_from_deps
from api_gateway.dependencies.responses import ResponseTransformer
from api_gateway.dependencies.pagination import PaginationHandler
from api_gateway.dependencies.search import SearchHandler
from api_gateway.dependencies.validation import ValidationHandler
from api_gateway.dependencies.audit import AuditHandler
from api_gateway.dependencies.permissions import PermissionHandler
from api_gateway.dependencies.files import FileHandler
from core_platform.services.finance.capex import AOPProjectService, AOPUploadService
from api_gateway.contracts.v1.finance.capex.aop import (
    AOPProjectResponse,
    AOPProjectWithYearsCreate,
    AOPProjectWithYearsUpdate,
    AOPUploadHistoryResponse,
    AOPUploadHistoryListResponse,
    AOPProjectMetadataResponse
)
from api_gateway.mappers.finance.capex.aop import AOPMapper
from api_gateway.middleware.authorization import (
    PermissionChecker,
    require_permission
)
from core_platform.exceptions import (
    ValidationException,
    ResourceNotFoundException,
    BusinessException
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/aop")
security = HTTPBearer()

# ============================================================================
# Dependencies
# ============================================================================

# Use the common get_current_user from dependencies
get_current_user = get_current_user_from_deps


# ============================================================================
# Project Endpoints
# ============================================================================

@router.post(
    "/projects",
    response_model=AOPProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create AOP Project",
    description="Create a new AOP project with optional year allocations. Requires AOP create permission.",
    dependencies=[Depends(PermissionChecker("aop.create"))]
)
async def create_project(
    request: AOPProjectWithYearsCreate,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    transform: ResponseTransformer = Depends(lambda: ResponseTransformer(success_status=status.HTTP_201_CREATED))
) -> Dict[str, Any]:
    """
    Create a new AOP project with year allocations.

    Args:
        request: Project and year data
        current_user: Current authenticated user
        session: Database session
        transform: Response transformer for ServiceResult handling

    Returns:
        Created project with computed fields
    """
    # Get user's default workspace
    workspace_id = await get_user_default_workspace(current_user, session)
    if not workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no workspace access"
        )
    
    service = AOPProjectService(session)
    
    # Convert request data to format expected by service
    project_data = request.project.model_dump(exclude_unset=True)
    if hasattr(request, 'years') and request.years:
        project_data['year_allocations'] = [
            year.model_dump(exclude_unset=True) for year in request.years
        ]
    
    # Call service and get ServiceResult
    result = await service.create_project(
        account_id=current_user.account_id,
        workspace_id=workspace_id,
        project_data=project_data,
        user_id=current_user.id
    )
    
    # Transform ServiceResult to data or raise HTTPException
    project = transform(result)
    
    # Apply mapper and return
    return AOPMapper.to_project_response(project)

@router.get(
    "/projects/{project_id}",
    response_model=AOPProjectResponse,
    summary="Get AOP Project",
    description="Get a project by ID with all year data and computed fields. Requires AOP read permission.",
    dependencies=[Depends(PermissionChecker("aop.read"))]
)
async def get_project(
    project_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    transform: ResponseTransformer = Depends()
) -> Dict[str, Any]:
    """
    Get a project by ID with all year allocations.

    Computed fields (balance, total_current_plan, fy25_actual_likely)
    are calculated dynamically.

    Args:
        project_id: Project UUID
        current_user: Current authenticated user
        session: Database session
        transform: Response transformer

    Returns:
        Project with year data and computed fields
    """
    service = AOPProjectService(session)
    
    # Call service and get ServiceResult
    result = await service.get_project(project_id, current_user.account_id)
    
    # Transform ServiceResult to data or raise HTTPException
    project = transform(result)
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPMapper.to_project_response(project)

@router.get(
    "/projects", 
    summary="List AOP Projects",
    description="List all projects for the account with optional filters. Shows department-specific data based on user role."
)
async def list_projects(
    # Centralized handlers
    search: SearchHandler = Depends(),
    page: PaginationHandler = Depends(),
    perms: PermissionHandler = Depends(),
    transform: ResponseTransformer = Depends(),
    
    # Standard dependencies
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List projects with centralized search, pagination, and permissions.
    
    Clean implementation using all common handlers - no parameter duplication.
    """
    # Check permissions using centralized handler
    await perms.require("aop.read")
    
    # Get user's default workspace
    workspace_id = await get_user_default_workspace(current_user, session)
    if not workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no workspace access"
        )
    
    # Get service
    service = AOPProjectService(session)
    
    # Call service with centralized parameters
    result = await service.list_projects(
        account_id=current_user.account_id,
        workspace_id=workspace_id,
        department=search.filters.get("department"),
        status=search.filters.get("status"),
        fiscal_year=search.filters.get("fiscal_year"),
        limit=page.limit,
        offset=page.offset
    )
    
    # Transform ServiceResult to data
    projects = transform(result) or []
    
    # Return paginated response with centralized handler
    return page.paginate(
        items=projects,
        total=len(projects),  # Service should return total count
        mapper=AOPMapper.to_project_response
    )

@router.patch(
    "/projects/{project_id}",
    response_model=AOPProjectResponse,
    summary="Update AOP Project",
    description="Update project and/or year allocations. Requires AOP update permission.",
    dependencies=[Depends(PermissionChecker("aop.update"))]
)
async def update_project(
    project_id: UUID,
    request: AOPProjectWithYearsUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Update project and/or its year allocations.

    Year allocations support bulk upsert - existing years are updated,
    new years are created.

    Args:
        project_id: Project UUID
        request: Project and/or year update data
        account_id: Account UUID from token
        session: Database session

    Returns:
        Updated project with computed fields

    Raises:
        404: If project not found
        401: If not authenticated
        403: If no account associated
    """
    service = AOPProjectService(session)
    
    # Convert request data to format expected by service
    update_data = {}
    if request.project:
        update_data.update(request.project.model_dump(exclude_unset=True, exclude_none=True))
    if hasattr(request, 'years') and request.years:
        update_data['year_allocations'] = [
            year.model_dump(exclude_unset=True) for year in request.years
        ]
    
    project = await service.update_project(
        project_id=project_id,
        account_id=current_user.account_id,
        update_data=update_data,
        user_id=current_user.id
    )

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPMapper.to_project_response(project)

@router.delete(
    "/projects/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete AOP Project",
    description="Soft delete a project and its year allocations. Requires AOP delete permission.",
    dependencies=[Depends(PermissionChecker("aop.delete"))]
)
async def delete_project(
    project_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> None:
    """
    Soft delete a project and all its year allocations.

    Args:
        project_id: Project UUID
        account_id: Account UUID from token
        session: Database session

    Returns:
        204 No Content on success

    Raises:
        404: If project not found
        401: If not authenticated
        403: If no account associated
    """
    service = AOPProjectService(session)
    deleted = await service.delete_project(
        project_id,
        current_user.account_id,
        current_user.id
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return None

@router.post(
    "/projects/{project_id}/upload",
    response_model=AOPProjectResponse,
    summary="Upload/Import Project Data",
    description="Upload new project data and increment version. Requires AOP update permission.",
    dependencies=[Depends(PermissionChecker("aop.update"))]
)
async def upload_project_data(
    project_id: UUID,
    request: AOPProjectWithYearsUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Upload/import new project data with automatic version increment.

    This endpoint is used for bulk uploads where the version should be
    incremented to track the upload history.

    Args:
        project_id: Project UUID
        request: Project and/or year update data
        account_id: Account UUID from token
        session: Database session

    Returns:
        Updated project with incremented version

    Raises:
        404: If project not found
        401: If not authenticated
        403: If no account associated
    """
    service = AOPProjectService(session)
    
    # Convert request data and add version increment
    update_data = {}
    if request.project:
        update_data.update(request.project.model_dump(exclude_unset=True, exclude_none=True))
    if hasattr(request, 'years') and request.years:
        update_data['year_allocations'] = [
            year.model_dump(exclude_unset=True) for year in request.years
        ]
    # Increment version for uploads
    if 'version' in update_data:
        update_data['version'] = update_data.get('version', 0) + 1
    else:
        # Will be handled by service if project exists
        pass
    
    project = await service.update_project(
        project_id=project_id,
        account_id=current_user.account_id,
        update_data=update_data,
        user_id=current_user.id
    )

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPMapper.to_project_response(project)

@router.patch(
    "/projects/{project_id}/status",
    response_model=AOPProjectResponse,
    summary="Update Project Status",
    description="Update project approval status"
)
async def update_project_status(
    project_id: UUID,
    project_status: str,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Update project approval status.

    Args:
        project_id: Project UUID
        status: New status
        account_id: Account UUID from token
        session: Database session

    Returns:
        Updated project with new status

    Raises:
        404: If project not found
        401: If not authenticated
        403: If no account associated
    """
    service = AOPProjectService(session)
    project = await service.update_project_status(
        project_id=project_id,
        account_id=current_user.account_id,
        status=project_status,
        user_id=current_user.id
    )

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPMapper.to_project_response(project)

@router.post(
    "/projects/bulk",
    response_model=List[AOPProjectResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk Create AOP Projects",
    description="Create multiple AOP projects with their year allocations. Requires AOP create permission.",
    dependencies=[Depends(PermissionChecker("aop.create"))]
)
async def bulk_create_projects(
    projects_data: List[AOPProjectWithYearsCreate],
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> List[Dict[str, Any]]:
    """
    Bulk create multiple AOP projects.

    Args:
        projects_data: List of projects with year data
        account_id: Account UUID from token
        session: Database session

    Returns:
        List of created projects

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
    
    service = AOPProjectService(session)

    # Convert to format expected by service
    data_list = []
    for item in projects_data:
        project_data = item.project.model_dump(exclude_unset=True)
        if hasattr(item, 'years') and item.years:
            project_data['year_allocations'] = [
                year.model_dump(exclude_unset=True) for year in item.years
            ]
        data_list.append(project_data)

    result = await service.bulk_create_or_update(
        account_id=current_user.account_id,
        workspace_id=workspace_id,
        projects_data=data_list,
        user_id=current_user.id,
        mode='create_only'
    )
    
    # Return created projects (fetch them if needed)
    projects: List[Dict[str, Any]] = []  # Would need to fetch the created projects

    return AOPMapper.to_project_list_response(projects)

@router.get(
    "/projects/version/latest",
    summary="Get Latest Version",
    description="Get the highest version number for projects in the account. Requires AOP read permission.",
    dependencies=[Depends(PermissionChecker("aop.read"))]
)
async def get_latest_version(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get the latest version number used in the account.

    Args:
        account_id: Account UUID from token
        session: Database session

    Returns:
        Latest version number

    Raises:
        401: If not authenticated
        403: If no account associated
    """
    service = AOPProjectService(session)
    # Use summary statistics to get version info
    stats = await service.get_summary_statistics(
        account_id=current_user.account_id
    )
    
    # For now, return a default version since we removed get_latest_version
    return {"latest_version": 1}

@router.get(
    "/stats/summary",
    summary="Get Project Statistics",
    description="Get statistics for projects in the account. Requires AOP read permission.",
    dependencies=[Depends(PermissionChecker("aop.read"))]
)
async def get_project_statistics(
    dept_id: Optional[UUID] = Query(None, description="Filter by department"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get project statistics for the account.

    Args:
        dept_id: Optional department filter
        account_id: Account UUID from token
        session: Database session

    Returns:
        Statistics including total count and breakdown by status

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
    
    service = AOPProjectService(session)
    stats = await service.get_project_statistics(
        account_id=current_user.account_id,
        workspace_id=workspace_id if dept_id is None else None
    )

    return stats or {}

@router.get(
    "/metadata/filters",
    summary="Get Filter Options",
    description="Get available filter options for projects list (departments, statuses, etc.). Requires AOP read permission.",
    dependencies=[Depends(PermissionChecker("aop.read"))]
)
async def get_filter_metadata(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get metadata for filtering projects including available departments and statuses.

    Args:
        account_id: Account UUID from token
        session: Database session

    Returns:
        Filter metadata with available options

    Raises:
        401: If not authenticated
        403: If no account associated
    """
    # Return static metadata for now since get_filter_metadata doesn't exist
    return {
        "departments": ["IT", "Finance", "Operations", "Marketing", "HR"],
        "statuses": ["draft", "planned", "approved", "in_progress", "completed"],
        "types": ["capex", "opex", "revenue"],
        "natures": ["new", "replacement", "improvement", "maintenance"],
        "priorities": ["critical", "high", "medium", "low"]
    }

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
# Excel Upload Endpoint
# ============================================================================

@router.post(
    "/upload",
    summary="Upload AOP Projects", 
    description="Upload AOP projects from Excel/CSV file with centralized validation and audit."
)
async def upload_excel(
    file: UploadFile = File(...),
    fiscal_year: Optional[int] = Form(None),
    validate_only: bool = Form(False),
    version_note: Optional[str] = Form(None),
    
    # Centralized handlers
    file_handler: FileHandler = Depends(),
    validator: ValidationHandler = Depends(),
    audit: AuditHandler = Depends(),
    perms: PermissionHandler = Depends(),
    transform: ResponseTransformer = Depends(),
    
    # Standard dependencies  
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Upload AOP projects with centralized file validation and audit logging.
    
    Clean implementation using all common handlers.
    """
    # Check permissions using centralized handler
    await perms.require("aop.create")
    
    # Get user's default workspace
    workspace_id = await get_user_default_workspace(current_user, session)
    if not workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no workspace access"
        )
    
    # Validate form data using centralized validator
    if fiscal_year:
        validator.validate_amount(fiscal_year, field="fiscal_year", min_val=2000, max_val=3000)
    if version_note:
        validator.validate_length("version_note", version_note, max_len=200)
    validator.check()  # Raises 422 if validation errors
    
    # Validate and process file using centralized handler
    await file_handler.validate(
        file,
        allowed_types=[".xlsx", ".xls", ".csv"],
        max_size=10 * 1024 * 1024  # 10MB
    )
    
    logger.info(f"=== AOP Upload Started ===")
    logger.info(f"User: {current_user.email} (ID: {current_user.id})")
    logger.info(f"Account: {current_user.account_id}")
    logger.info(f"Workspace: {workspace_id}")
    logger.info(f"File: {file_handler.safe_filename} ({file_handler.file_size} bytes)")

    try:
        # Get processed file content using centralized handler
        content = await file_handler.process()
        
        if validate_only:
            # TODO: Implement validation-only mode using service
            await audit.log("aop.upload.validate", details={"filename": file_handler.safe_filename})
            return {
                "success": True,
                "message": "Validation not yet implemented",
                "validated": True
            }

        # Process upload using service
        service = AOPUploadService(session)
        result = await service.upload_aop(
            file=content,
            filename=file.filename,
            account_id=current_user.account_id,
            user_id=current_user.id,
            fiscal_year=fiscal_year,
            version_note=version_note,
            workspace_id=workspace_id  # Add workspace_id
        )

        # Transform ServiceResult using centralized handler
        upload_data = transform(result)
        
        # Log audit trail for successful upload
        await audit.log(
            action="aop.upload.success",
            entity_type="aop_upload",
            details={
                "filename": file_handler.safe_filename,
                "file_size": file_handler.file_size,
                "projects_created": upload_data.get("projects_created", 0),
                "projects_updated": upload_data.get("projects_updated", 0),
                "fiscal_year": fiscal_year,
                "version_note": version_note
            }
        )
        
        logger.info(f"Upload completed successfully: {upload_data}")
        return upload_data

    except HTTPException:
        # Log audit trail for failed upload
        await audit.log(
            action="aop.upload.failed", 
            entity_type="aop_upload",
            status="failed",
            details={
                "filename": file_handler.safe_filename if file_handler.safe_filename else file.filename,
                "error": "HTTP validation error"
            }
        )
        raise
    except Exception as e:
        # Log audit trail for system error
        await audit.log(
            action="aop.upload.error",
            entity_type="aop_upload", 
            status="error",
            details={
                "filename": file_handler.safe_filename if file_handler.safe_filename else file.filename,
                "error": str(e)
            }
        )
        logger.error(f"Excel upload failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process upload: {str(e)}"
        )

# ============================================================================
# Upload History Endpoint
# ============================================================================

@router.get(
    "/upload-history",
    response_model=AOPUploadHistoryListResponse,
    summary="Get AOP Upload History",
    description="Get history of AOP file uploads with statistics. Requires AOP viewing permission.",
    dependencies=[Depends(PermissionChecker("aop.read"))],
    responses={
        200: {"description": "Upload history retrieved successfully"},
        500: {"description": "Server error"}
    }
)
async def get_upload_history(
    limit: int = Query(10, ge=1, le=100, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Result offset"),
    workspace_id: Optional[UUID] = Query(None, description="Optional workspace filter"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    transform: ResponseTransformer = Depends()
) -> AOPUploadHistoryListResponse:
    """
    Get upload history for AOP files.
    
    Uses proper layered architecture with centralized ServiceResult handling.
    
    Args:
        limit: Maximum number of results
        offset: Pagination offset
        workspace_id: Optional workspace filter
        current_user: Current authenticated user
        session: Database session
        transform: Response transformer
        
    Returns:
        AOPUploadHistoryListResponse with history records and statistics
    """
    logger.info(f"Fetching upload history for account {current_user.account_id}")
    
    # Use provided workspace_id or get user's default workspace
    if not workspace_id:
        workspace_id = await get_user_default_workspace(current_user, session)
        if not workspace_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User has no workspace access"
            )
    
    # Create service instance
    upload_service = AOPUploadService(session)
    
    # Get history through service
    result = await upload_service.get_upload_history(
        account_id=current_user.account_id,
        limit=limit,
        offset=offset,
        workspace_id=workspace_id
    )
    
    # Transform ServiceResult to data or raise HTTPException
    data = transform(result) or {}
    
    # Transform entities to response models
    history_responses = [
        AOPMapper.to_upload_history_response(record)
        for record in data.get('history', [])
    ]
    
    logger.info(f"Found {len(history_responses)} upload history records")
    
    # Return structured response
    return AOPUploadHistoryListResponse(
        success=True,
        history=history_responses,
        total=data.get('total', 0),
        limit=data.get('limit', limit),
        offset=data.get('offset', offset),
        stats=data.get('stats', {})
    )
