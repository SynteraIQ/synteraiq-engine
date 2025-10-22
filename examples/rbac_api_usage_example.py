"""
Example: How to use RBAC Access Middleware in API endpoints

This shows the correct way to implement RBAC without violating
clean architecture principles.
"""

from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from core_platform.services.finance.capex.aop_project_service import AOPProjectService
from core_platform.services.interfaces.service_protocols import ServiceResult


# Example API endpoint with RBAC
async def list_proposals_with_rbac(
    account_id: UUID,
    workspace_id: Optional[UUID] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_db_session),  # Dependency injection
    current_user_id: UUID = Depends(get_current_user_id)  # From auth middleware
) -> ServiceResult:
    """
    List CapEx proposals with RBAC filtering.

    This endpoint demonstrates the correct architecture:
    1. API layer handles RBAC validation
    2. Service layer receives pre-validated context
    3. No direct DB calls in service layer
    """

    # Step 1: Initialize RBAC middleware
    rbac_middleware = RBACAccessMiddleware(session)

    # Step 2: Get workspace context (validates access)
    try:
        workspace_context = await rbac_middleware.get_workspace_context(
            user_id=current_user_id,
            requested_workspace_id=workspace_id
        )
    except HTTPException as e:
        # Access denied - return error
        return ServiceResult(
            success=False,
            message=e.detail,
            data={"proposals": [], "total": 0, "pagination": {}}
        )

    # Step 3: Initialize service with pre-validated context
    proposal_service = CapExProposalService(
        session=session,
        current_user_id=current_user_id
    )

    # Step 4: Call service with validated workspace_id
    result = await proposal_service.list_proposals(
        account_id=account_id,
        workspace_id=workspace_context["effective_workspace_id"],
        status=status,
        category=category,
        limit=limit,
        offset=offset
    )

    return result


# Example API endpoint for projects
async def list_projects_with_rbac(
    account_id: UUID,
    workspace_id: Optional[UUID] = None,
    department: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    session: AsyncSession = Depends(get_db_session),
    current_user_id: UUID = Depends(get_current_user_id)
) -> ServiceResult:
    """
    List AOP projects with RBAC filtering.
    """

    # Step 1: Initialize RBAC middleware
    rbac_middleware = RBACAccessMiddleware(session)

    # Step 2: Get workspace context
    try:
        workspace_context = await rbac_middleware.get_workspace_context(
            user_id=current_user_id,
            requested_workspace_id=workspace_id
        )
    except HTTPException as e:
        return ServiceResult(
            success=False,
            message=e.detail,
            data={"items": [], "total": 0, "pagination": {}}
        )

    # Step 3: Initialize service
    project_service = AOPProjectService(
        session=session,
        current_user_id=current_user_id
    )

    # Step 4: Call service with validated context
    result = await project_service.list_projects(
        account_id=account_id,
        workspace_id=workspace_context["effective_workspace_id"],
        department=department,
        status=status,
        limit=limit,
        offset=offset
    )

    return result


# Example with department filtering
async def list_proposals_by_department_with_rbac(
    account_id: UUID,
    department_id: UUID,
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_db_session),
    current_user_id: UUID = Depends(get_current_user_id)
) -> ServiceResult:
    """
    List proposals by department with RBAC filtering.
    """

    # Step 1: Initialize RBAC middleware
    rbac_middleware = RBACAccessMiddleware(session)

    # Step 2: Validate both workspace and department access
    try:
        workspace_context = await rbac_middleware.get_workspace_context(
            user_id=current_user_id,
            requested_workspace_id=workspace_id
        )

        department_context = await rbac_middleware.get_department_context(
            user_id=current_user_id,
            requested_department_id=department_id
        )
    except HTTPException as e:
        return ServiceResult(
            success=False,
            message=e.detail,
            data={"proposals": [], "total": 0, "pagination": {}}
        )

    # Step 3: Initialize service
    proposal_service = CapExProposalService(
        session=session,
        current_user_id=current_user_id
    )

    # Step 4: Call service with validated context
    result = await proposal_service.list_proposals(
        account_id=account_id,
        workspace_id=workspace_context["effective_workspace_id"],
        # Add department filtering to service if needed
        limit=50,
        offset=0
    )

    return result


# Helper functions (these would be in your existing auth/db modules)
async def get_db_session() -> AsyncSession:
    """Get database session - implement based on your setup"""
    pass

async def get_current_user_id() -> UUID:
    """Get current user ID from auth - implement based on your setup"""
    pass
