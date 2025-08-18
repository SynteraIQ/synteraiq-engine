"""
AOP Project Router for API Gateway

Handles AOP project management endpoints with year allocations.
"""

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.core.token_service import decode_token
from core_platform.services.finance.capex import AOPProjectService, AOPUploadService
from core_platform.schemas.finance.capex import (
    AOPProjectResponse,
    AOPProjectWithYearsCreate,
    AOPProjectWithYearsUpdate
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/aop", tags=["AOP Projects"])
security = HTTPBearer()


# ============================================================================
# Dependencies
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Get current user from JWT token.

    Args:
        credentials: Bearer token from Authorization header

    Returns:
        Decoded JWT payload

    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        return payload
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )


async def get_account_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
    """
    Extract account ID from current user.

    Args:
        current_user: Decoded JWT payload

    Returns:
        Account UUID

    Raises:
        HTTPException: If account_id not in token
    """
    account_id = current_user.get("account_id")
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No account associated with user"
        )
    return UUID(account_id)


# ============================================================================
# Project Endpoints
# ============================================================================

@router.post(
    "/projects",
    response_model=AOPProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create AOP Project",
    description="Create a new AOP project with optional year allocations"
)
async def create_project(
    request: AOPProjectWithYearsCreate,
    account_id: UUID = Depends(get_account_id),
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
        project = await service.create_project(
            account_id=account_id,
            data=request.project,
            years=request.years
        )

        return AOPProjectResponse.model_validate(project)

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
    description="Get a project by ID with all year data and computed fields"
)
async def get_project(
    project_id: UUID,
    account_id: UUID = Depends(get_account_id),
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
    project = await service.get_project(project_id, account_id)

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPProjectResponse.model_validate(project)


@router.get(
    "/projects",
    response_model=List[AOPProjectResponse],
    summary="List AOP Projects",
    description="List all projects for the account with optional filters"
)
async def list_projects(
    dept_id: Optional[UUID] = Query(None, description="Filter by department ID"),
    department: Optional[str] = Query(None, description="Filter by department name"),
    status: Optional[str] = Query(None, description="Filter by status"),
    project_type: Optional[str] = Query(None, description="Filter by project type"),
    min_budget: Optional[float] = Query(None, description="Minimum total budget"),
    max_budget: Optional[float] = Query(None, description="Maximum total budget"),
    search: Optional[str] = Query(None, description="Search in project name or description"),
    limit: int = Query(100, ge=1, le=500, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Result offset"),
    account_id: UUID = Depends(get_account_id),
    session: AsyncSession = Depends(get_async_session)
):
    """
    List projects for the account with optional filtering including budget range.

    Args:
        dept_id: Optional department UUID filter
        department: Optional department name filter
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
        account_id=account_id,
        dept_id=dept_id,
        department=department,
        status=status,
        project_type=project_type,
        min_budget=Decimal(str(min_budget)) if min_budget is not None else None,
        max_budget=Decimal(str(max_budget)) if max_budget is not None else None,
        search=search,
        limit=limit,
        offset=offset
    )

    return [AOPProjectResponse.model_validate(p) for p in projects]


@router.patch(
    "/projects/{project_id}",
    response_model=AOPProjectResponse,
    summary="Update AOP Project",
    description="Update project and/or year allocations"
)
async def update_project(
    project_id: UUID,
    request: AOPProjectWithYearsUpdate,
    account_id: UUID = Depends(get_account_id),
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
    project = await service.update_project(
        project_id=project_id,
        account_id=account_id,
        data=request.project,
        years=request.years
    )

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPProjectResponse.model_validate(project)


@router.delete(
    "/projects/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete AOP Project",
    description="Soft delete a project and its year allocations"
)
async def delete_project(
    project_id: UUID,
    account_id: UUID = Depends(get_account_id),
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
    deleted = await service.delete_project(project_id, account_id)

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
    description="Upload new project data and increment version"
)
async def upload_project_data(
    project_id: UUID,
    request: AOPProjectWithYearsUpdate,
    account_id: UUID = Depends(get_account_id),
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
    project = await service.update_project(
        project_id=project_id,
        account_id=account_id,
        data=request.project,
        years=request.years,
        increment_version=True  # Always increment version for uploads
    )

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPProjectResponse.model_validate(project)


@router.patch(
    "/projects/{project_id}/status",
    response_model=AOPProjectResponse,
    summary="Update Project Status",
    description="Update project approval status"
)
async def update_project_status(
    project_id: UUID,
    status: str,
    account_id: UUID = Depends(get_account_id),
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
        account_id=account_id,
        status=status
    )

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )

    return AOPProjectResponse.model_validate(project)


@router.post(
    "/projects/bulk",
    response_model=List[AOPProjectResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk Create AOP Projects",
    description="Create multiple AOP projects with their year allocations"
)
async def bulk_create_projects(
    projects_data: List[AOPProjectWithYearsCreate],
    account_id: UUID = Depends(get_account_id),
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
    data_list = [
        {
            "project": item.project.model_dump(exclude_unset=True),
            "years": [year.model_dump(exclude_unset=True) for year in item.years]
        }
        for item in projects_data
    ]

    projects = await service.bulk_create_projects(account_id, data_list)

    return [AOPProjectResponse.model_validate(p) for p in projects]


@router.get(
    "/projects/version/latest",
    summary="Get Latest Version",
    description="Get the highest version number for projects in the account"
)
async def get_latest_version(
    account_id: UUID = Depends(get_account_id),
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
    latest_version = await service.get_latest_version(account_id)

    return {"latest_version": latest_version}


@router.get(
    "/stats/summary",
    summary="Get Project Statistics",
    description="Get statistics for projects in the account"
)
async def get_project_statistics(
    dept_id: Optional[UUID] = Query(None, description="Filter by department"),
    account_id: UUID = Depends(get_account_id),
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
    stats = await service.get_project_statistics(account_id, dept_id)

    return stats


@router.get(
    "/metadata/filters",
    summary="Get Filter Options",
    description="Get available filter options for projects list (departments, statuses, etc.)"
)
async def get_filter_metadata(
    account_id: UUID = Depends(get_account_id),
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
    service = AOPProjectService(session)
    metadata = await service.get_filter_metadata(account_id)

    return metadata


# ============================================================================
# Excel Upload Endpoint
# ============================================================================

@router.post(
    "/upload",
    summary="Upload AOP Projects",
    description="Upload AOP projects from Excel/CSV file with automatic validation and processing"
)
async def upload_excel(
    file: UploadFile = File(...),
    fiscal_year: Optional[int] = Form(None),
    validate_only: bool = Form(False),
    version_note: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
    account_id: UUID = Depends(get_account_id),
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
    # Check file extension
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided"
        )

    filename = file.filename.lower()
    if not (filename.endswith('.xlsx') or filename.endswith('.xls') or filename.endswith('.csv')):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file format. Please upload Excel (.xlsx, .xls) or CSV file"
        )

    try:
        # Read file content
        content = await file.read()

        if validate_only:
            # Just validate without saving
            logger.info(f"Validating upload for account {account_id}")
            # TODO: Implement validation-only mode
            return {
                "success": True,
                "message": "Validation not yet implemented",
                "validated": True
            }

        # Process upload
        service = AOPUploadService(session)
        user_id = UUID(current_user.get("user_id", current_user.get("sub")))

        result = await service.upload_aop(
            file=content,
            filename=file.filename,
            account_id=account_id,
            user_id=user_id,
            version_note=version_note
        )

       
        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Excel upload failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process upload: {str(e)}"
        )
