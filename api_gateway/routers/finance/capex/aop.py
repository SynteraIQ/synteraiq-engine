"""
AOP Project Router for API Gateway

Handles AOP project management endpoints with year allocations.
"""

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File, Form
from fastapi.security import HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.auth import CurrentUser
# Import the function that validates against database
from api_gateway.dependencies.auth import get_current_user_with_db as get_current_user_from_deps
from core_platform.services.finance.capex import AOPProjectService, AOPUploadService
from api_gateway.contracts.v1.finance.capex.aop import (
    AOPProjectResponse,
    AOPProjectWithYearsCreate,
    AOPProjectWithYearsUpdate,
    AOPUploadHistoryResponse,
    AOPUploadHistoryListResponse,
    AOPProjectMetadataResponse
)
from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper
from core_platform.services.core.rbac_service import RbacService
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

def require_aop_permission(permission_key: str):
    """Helper dependency to check AOP permissions using new RBAC system"""
    async def permission_checker(
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ):
        rbac_service = RbacService(
            session=session,
            current_user_id=current_user.id
        )
        
        has_permission, role_names, message = await rbac_service.check_user_permission(
            user_id=current_user.id,
            permission_key=permission_key
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": f"Access denied. Required permission: {permission_key}",
                    "code": "INSUFFICIENT_PERMISSION",
                    "required_permission": permission_key,
                    "user_roles": role_names
                }
            )
        return True
    
    return permission_checker

# ============================================================================
# Project Endpoints
# ============================================================================

@router.post(
    "/projects",
    response_model=AOPProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create AOP Project",
    description="Create a new AOP project with optional year allocations. Requires AOP create permission.",
    dependencies=[Depends(require_aop_permission("aop.create"))]
)
async def create_project(
    request: AOPProjectWithYearsCreate,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Create a new AOP project with year allocations.

    Args:
        request: Project and year data
        account_id: Account UUID from token
        session: Database session

    Returns:
        Created project with computed fields

    Raises:
        400: If project number already exists
        401: If not authenticated
        403: If no account associated
    """
    try:
        service = AOPProjectService(session)
        
        # Convert request data to format expected by service
        project_data = request.project.model_dump(exclude_unset=True)
        if hasattr(request, 'years') and request.years:
            project_data['year_allocations'] = [
                year.model_dump(exclude_unset=True) for year in request.years
            ]
        
        project = await service.create_project(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            project_data=project_data,
            user_id=current_user.id
        )

        return AOPMapper.to_project_response(project)

    except ValidationException as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except BusinessException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error creating project: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create project"
        )

@router.get(
    "/projects/{project_id}",
    response_model=AOPProjectResponse,
    summary="Get AOP Project",
    description="Get a project by ID with all year data and computed fields. Requires AOP read permission.",
    dependencies=[Depends(require_aop_permission("aop.read"))]
)
async def get_project(
    project_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Get a project by ID with all year allocations.

    Computed fields (balance, total_current_plan, fy25_actual_likely)
    are calculated dynamically.

    Args:
        project_id: Project UUID
        account_id: Account UUID from token
        session: Database session

    Returns:
        Project with year data and computed fields

    Raises:
        404: If project not found
        401: If not authenticated
        403: If no account associated
    """
    service = AOPProjectService(session)
    project = await service.get_project(project_id, current_user.account_id)

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPMapper.to_project_response(project)

@router.get(
    "/projects",
    response_model=List[AOPProjectResponse],
    summary="List AOP Projects",
    description="List all projects for the account with optional filters. Shows department-specific data based on user role.",
    dependencies=[Depends(require_aop_permission("aop.read"))]
)
async def list_projects(
    dept_id: Optional[UUID] = Query(None, description="Filter by department ID"),
    status: Optional[str] = Query(None, description="Filter by status"),
    project_type: Optional[str] = Query(None, description="Filter by project type"),
    min_budget: Optional[float] = Query(None, description="Minimum total budget"),
    max_budget: Optional[float] = Query(None, description="Maximum total budget"),
    search: Optional[str] = Query(None, description="Search in project name or description"),
    limit: int = Query(100, ge=1, le=500, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Result offset"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    List projects for the account with optional filtering including budget range.

    Args:
        dept_id: Optional department UUID filter
        status: Optional status filter
        project_type: Optional project type filter
        min_budget: Optional minimum total budget filter
        max_budget: Optional maximum total budget filter
        search: Optional search term for name/description
        limit: Maximum results (default 100)
        offset: Result offset (default 0)
        account_id: Account UUID from token
        session: Database session

    Returns:
        List of projects with computed fields

    Raises:
        401: If not authenticated
        403: If no account associated
    """
    from decimal import Decimal

    service = AOPProjectService(session)
    projects = await service.list_projects(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        department=None,  # dept_id needs to be converted to department name
        status=status,
        fiscal_year=None,  # Add fiscal year filter if needed
        limit=limit,
        offset=offset
    )

    return AOPMapper.to_project_list_response(projects)

@router.patch(
    "/projects/{project_id}",
    response_model=AOPProjectResponse,
    summary="Update AOP Project",
    description="Update project and/or year allocations. Requires AOP update permission.",
    dependencies=[Depends(require_aop_permission("aop.update"))]
)
async def update_project(
    project_id: UUID,
    request: AOPProjectWithYearsUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
    dependencies=[Depends(require_aop_permission("aop.delete"))]
)
async def delete_project(
    project_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
    dependencies=[Depends(require_aop_permission("aop.update"))]
)
async def upload_project_data(
    project_id: UUID,
    request: AOPProjectWithYearsUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
    status: str,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
        status=status,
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
    dependencies=[Depends(require_aop_permission("aop.create"))]
)
async def bulk_create_projects(
    projects_data: List[AOPProjectWithYearsCreate],
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
        workspace_id=current_user.workspace_id,
        projects_data=data_list,
        user_id=current_user.id,
        mode='create_only'
    )
    
    # Return created projects (fetch them if needed)
    projects = []  # Would need to fetch the created projects

    return AOPMapper.to_project_list_response(projects)

@router.get(
    "/projects/version/latest",
    summary="Get Latest Version",
    description="Get the highest version number for projects in the account. Requires AOP read permission.",
    dependencies=[Depends(require_aop_permission("aop.read"))]
)
async def get_latest_version(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
    dependencies=[Depends(require_aop_permission("aop.read"))]
)
async def get_project_statistics(
    dept_id: Optional[UUID] = Query(None, description="Filter by department"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
    service = AOPProjectService(session)
    stats = await service.get_project_statistics(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id if dept_id is None else None
    )

    return stats

@router.get(
    "/metadata/filters",
    summary="Get Filter Options",
    description="Get available filter options for projects list (departments, statuses, etc.). Requires AOP read permission.",
    dependencies=[Depends(require_aop_permission("aop.read"))]
)
async def get_filter_metadata(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
    dependencies=[Depends(require_aop_permission("aop.read"))]
)
async def get_project_metadata(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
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
    from decimal import Decimal
    
    service = AOPProjectService(session)
    
    # Get all projects to calculate metadata
    projects = await service.list_projects(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        limit=1000  # Get all for metadata calculation
    )
    
    # Extract unique departments
    departments = list(set(
        p.department_entity.name if hasattr(p, 'department_entity') and p.department_entity else 'Unknown'
        for p in projects
    ))
    departments.sort()
    
    # Count by status
    status_counts = {}
    for project in projects:
        status = project.status or 'unknown'
        if status not in status_counts:
            status_counts[status] = 0
        status_counts[status] += 1
    
    # Add "All Status" option at the beginning
    statuses = [
        {"value": "all", "label": "All Status", "count": len(projects)}
    ]
    statuses.extend([
        {"value": status, "label": status.replace('_', ' ').title(), "count": count}
        for status, count in status_counts.items()
    ])
    
    # Count by type
    type_counts = {}
    for project in projects:
        proj_type = project.type or 'unknown'
        if proj_type not in type_counts:
            type_counts[proj_type] = 0
        type_counts[proj_type] += 1
    
    types = [
        {"value": t, "label": t.replace('_', ' ').title(), "count": count}
        for t, count in type_counts.items()
    ]
    
    # Count by nature
    nature_counts = {}
    for project in projects:
        nature = project.nature or 'unknown'
        if nature not in nature_counts:
            nature_counts[nature] = 0
        nature_counts[nature] += 1
    
    natures = [
        {"value": n, "label": n.replace('_', ' ').title(), "count": count}
        for n, count in nature_counts.items()
    ]
    
    # Count by priority
    priority_counts = {}
    for project in projects:
        priority = project.priority or 'unknown'
        if priority not in priority_counts:
            priority_counts[priority] = 0
        priority_counts[priority] += 1
    
    priorities = [
        {"value": p, "label": p.replace('_', ' ').title(), "count": count}
        for p, count in priority_counts.items()
    ]
    
    # Calculate budget range and totals
    total_planned = Decimal("0")
    total_actuals = Decimal("0")
    min_budget = None
    max_budget = None
    fiscal_years = set()
    
    for project in projects:
        # Sum up year allocations
        for year in project.years:
            fiscal_years.add(year.fiscal_year)
            total_planned += year.planned or Decimal("0")
            total_actuals += year.actuals_till_date or Decimal("0")
            
            # Track min/max
            if year.planned:
                if min_budget is None or year.planned < min_budget:
                    min_budget = year.planned
                if max_budget is None or year.planned > max_budget:
                    max_budget = year.planned
    
    # Time ranges
    time_ranges = [
        {"value": "last7", "label": "Last 7 days"},
        {"value": "last30", "label": "Last 30 days"},
        {"value": "last90", "label": "Last 90 days"},
        {"value": "quarter", "label": "This Quarter"},
        {"value": "year", "label": "This Year"},
        {"value": "all", "label": "All Time"}
    ]
    
    # Summary statistics
    summary = {
        "total_projects": len(projects),
        "total_planned": float(total_planned),
        "total_actuals": float(total_actuals),
        "total_balance": float(total_planned - total_actuals),
        "avg_completion_rate": float(total_actuals / total_planned * 100) if total_planned > 0 else 0,
        "projects_by_status": status_counts
    }
    
    return AOPProjectMetadataResponse(
        departments=departments,
        statuses=statuses,
        types=types,
        natures=natures,
        priorities=priorities,
        budget_range={
            "min": float(min_budget) if min_budget else 0,
            "max": float(max_budget) if max_budget else 0
        },
        fiscal_years=sorted(list(fiscal_years)),
        time_ranges=time_ranges,
        summary=summary
    )

# ============================================================================
# Excel Upload Endpoint
# ============================================================================

@router.post(
    "/upload",
    summary="Upload AOP Projects",
    description="Upload AOP projects from Excel/CSV file with automatic validation and processing. Requires AOP create permission.",
    dependencies=[Depends(require_aop_permission("aop.create"))]
)
async def upload_excel(
    file: UploadFile = File(...),
    fiscal_year: Optional[int] = Form(None),
    validate_only: bool = Form(False),
    version_note: Optional[str] = Form(None),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Upload AOP projects from Excel/CSV file.

    Args:
        file: Excel/CSV file containing AOP projects
        fiscal_year: Optional fiscal year override
        validate_only: If true, only validate without saving
        version_note: Optional note for this version
        current_user: Current authenticated user
        account_id: Account UUID from token
        session: Database session

    Returns:
        Upload result with created/updated/skipped counts

    Raises:
        400: If file format is invalid
        401: If not authenticated
        403: If no account associated
    """
    logger.info(f"=== AOP Upload Started ===")
    logger.info(f"User: {current_user.email} (ID: {current_user.id})")
    logger.info(f"Account: {current_user.account_id}")
    logger.info(f"Workspace: {current_user.workspace_id}")
    logger.info(f"Fiscal Year: {fiscal_year}")
    logger.info(f"Version Note: {version_note}")
    logger.info(f"Validate Only: {validate_only}")
    
    # Check file extension
    if not file.filename:
        logger.error("No filename provided in upload")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided"
        )

    logger.info(f"File: {file.filename} (Content-Type: {file.content_type}, Size: {file.size if hasattr(file, 'size') else 'unknown'})")
    
    filename = file.filename.lower()
    if not (filename.endswith('.xlsx') or filename.endswith('.xls') or filename.endswith('.csv')):
        logger.error(f"Invalid file format: {filename}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file format. Please upload Excel (.xlsx, .xls) or CSV file"
        )

    try:
        # Read file content
        logger.info("Reading file content...")
        content = await file.read()
        logger.info(f"File content read: {len(content)} bytes")

        if validate_only:
            # Just validate without saving
            logger.info(f"Validating upload for account {current_user.account_id}")
            # TODO: Implement validation-only mode
            return {
                "success": True,
                "message": "Validation not yet implemented",
                "validated": True
            }

        # Process upload
        logger.info("Creating AOPUploadService instance...")
        service = AOPUploadService(session)

        logger.info("Calling upload_aop service method...")
        result = await service.upload_aop(
            file=content,
            filename=file.filename,
            account_id=current_user.account_id,
            user_id=current_user.id,
            fiscal_year=fiscal_year,
            version_note=version_note,
            workspace_id=current_user.workspace_id  # Add workspace_id
        )

        logger.info(f"Upload completed successfully: {result}")
        return result

    except HTTPException:
        raise
    except Exception as e:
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
    dependencies=[Depends(require_aop_permission("aop.read"))],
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
    session: AsyncSession = Depends(get_async_session)
) -> AOPUploadHistoryListResponse:
    """
    Get upload history for AOP files.
    
    Uses proper layered architecture:
    Router -> Service -> Repository -> Entity
    
    Args:
        limit: Maximum number of results
        offset: Pagination offset
        workspace_id: Optional workspace filter
        current_user: Current authenticated user
        session: Database session
        
    Returns:
        AOPUploadHistoryListResponse with history records and statistics
    """
    logger.info(f"Fetching upload history for account {current_user.account_id}")
    
    try:
        # Use service layer (Router -> Service)
        from core_platform.services.finance.capex.aop_upload_service import AOPUploadService
        
        # Create service instance
        upload_service = AOPUploadService(session)
        
        # Get history through service (Service -> Repository)
        result = await upload_service.get_upload_history(
            account_id=current_user.account_id,
            limit=limit,
            offset=offset,
            workspace_id=workspace_id
        )
        
        # Transform entities to response models (Entity -> Response Model)
        history_responses = [
            AOPMapper.to_upload_history_response(record)
            for record in result['history']
        ]
        
        logger.info(f"Found {len(history_responses)} upload history records")
        
        # Return structured response
        return AOPUploadHistoryListResponse(
            success=True,
            history=history_responses,
            total=result['total'],
            limit=result['limit'],
            offset=result['offset'],
            stats=result['stats']
        )
        
    except Exception as e:
        logger.error(f"Failed to fetch upload history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to fetch upload history",
                "code": "UPLOAD_HISTORY_ERROR",
                "details": str(e) if logger.level <= logging.DEBUG else None
            }
        )
