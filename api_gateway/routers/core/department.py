"""
Department Router - Clean Architecture

Uses Pydantic models for request validation to generate proper Swagger documentation.
All database operations through service layer.
No business logic in router.
"""

import logging
from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.services.core.user_context_service import UserContextService
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.core.department import DepartmentMapper
from core_platform.services.core.department_service import DepartmentService
from api_gateway.contracts.v1.core.department import (
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    DepartmentFilters
)
from api_gateway.utils.pagination_helper import build_paginated_response

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/departments", tags=["Departments"])




# ============================================================================
# Department CRUD Endpoints
# ============================================================================

@router.post("", summary="Create department")
async def create_department(
    request_body: DepartmentCreateRequest,
    _: bool = Depends(PermissionChecker("department.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new department.

    Requires permission: department.create
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="create_department",
        account_id=current_user.account_id,
        created_by=current_user.id,
        **request_body.model_dump(exclude_unset=True)
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
        )

    transformed = DepartmentMapper.to_response_dict(service_result.data)
    return handler.success_response(
        data=transformed,
        message="Department created successfully"
    )


@router.get("/{department_id}", summary="Get department by ID")
async def get_department(
    department_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department by ID. Non-admin users may only access departments they belong to.
    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="get_department",
        department_id=department_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "GET_ERROR"
        )

    # Enforce department access: non-admin may only view departments they have access to
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    if accessible_dept_ids is not None and service_result.data.id not in accessible_dept_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this department",
        )

    transformed = transform_department_entity_to_response(service_result.data)
    return handler.success_response(
        data=transformed,
        message="Department retrieved successfully"
    )


@router.put("/{department_id}", summary="Update department")
async def update_department(
    department_id: UUID,
    request_body: DepartmentUpdateRequest,
    _: bool = Depends(PermissionChecker("department.update")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Update a department.

    Requires permission: department.update
    """
    handler = ServiceHandler(session, current_user)

    update_data = request_body.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="update_department",
        department_id=department_id,
        account_id=current_user.account_id,
        updated_by=current_user.id,
        **update_data
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPDATE_ERROR"
        )

    transformed = DepartmentMapper.to_response_dict(service_result.data)
    return handler.success_response(
        data=transformed,
        message="Department updated successfully"
    )


@router.delete("/{department_id}", summary="Delete department")
async def delete_department(
    department_id: UUID,
    _: bool = Depends(PermissionChecker("department.delete")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Soft delete a department.

    Requires permission: department.delete
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="delete_department",
        department_id=department_id,
        account_id=current_user.account_id,
        deleted_by=current_user.id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "DELETE_ERROR"
        )

    return handler.success_response(
        data={"deleted": True},
        message="Department deleted successfully"
    )


@router.get("", summary="Search and list departments")
async def search_departments(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=500, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by name, code, or description"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    parent_id: Optional[UUID] = Query(None, description="Filter by parent department"),
    manager_id: Optional[UUID] = Query(None, description="Filter by manager"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Search and list departments with pagination and filtering.
    Non-admin users see only departments they have access to (their memberships).

    Supports:
    - Text search across name, code, description
    - Filter by active status, parent department, manager
    - Pagination

    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)

    # Enforce department access: admin sees all; non-admin restricted to their departments
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="list_departments",
        account_id=current_user.account_id,
        page=page,
        page_size=page_size,
        search=search,
        is_active=is_active,
        parent_id=parent_id,
        department_ids=accessible_dept_ids
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )

    # Transform items using mapper
    items = service_result.data.get("items", [])
    transformed_items = [DepartmentMapper.to_response_dict(dept) for dept in items]

    # Get pagination info from service
    pagination_data = service_result.data.get("pagination", {})
    total = pagination_data.get("total_count", 0)

    logger.info(f"Found {len(transformed_items)} departments (page {page})")

    return build_paginated_response(
        handler=handler,
        data=transformed_items,
        message=f"Found {len(transformed_items)} departments",
        page=page,
        page_size=page_size,
        total=total,
        filters_applied={
            "search": search,
            "is_active": is_active,
            "parent_id": str(parent_id) if parent_id else None,
            "manager_id": str(manager_id) if manager_id else None
        }
    )




@router.get("/hierarchy", summary="Get department hierarchy")
async def get_department_hierarchy(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department hierarchy for the account.
    Non-admin users see only departments they have access to.

    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)

    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="get_department_hierarchy",
        account_id=current_user.account_id,
        department_ids=accessible_dept_ids
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HIERARCHY_ERROR"
        )

    departments = [DepartmentMapper.to_response_dict(dept) for dept in service_result.data]
    return handler.success_response(
        data={"departments": departments},
        message="Department hierarchy retrieved successfully"
    )


@router.get("/by-code/{code}", summary="Get department by code")
async def get_department_by_code(
    code: str,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department by code. Non-admin users may only access departments they belong to.
    Department codes are unique within an account.
    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="get_department_by_code",
        account_id=current_user.account_id,
        code=code
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "GET_ERROR"
        )

    # Enforce department access
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    if accessible_dept_ids is not None and service_result.data.id not in accessible_dept_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this department",
        )

    transformed = DepartmentMapper.to_response_dict(service_result.data)
    return handler.success_response(
        data=transformed,
        message="Department retrieved successfully"
    )
