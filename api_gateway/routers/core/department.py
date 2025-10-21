"""
Department Router - Clean Architecture

Uses Pydantic models for request validation to generate proper Swagger documentation.
All database operations through service layer.
No business logic in router.
"""

import logging
from typing import Dict, Any, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.core.department import DepartmentMapper
from core_platform.services.core.department_service import DepartmentService
from api_gateway.contracts.v1.core.department import (
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    DepartmentFilters
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/departments", tags=["Departments"])


# ============================================================================
# Helper Functions for Consistent Data Transformation
# ============================================================================
def transform_department_entity_to_response(department: Any) -> Dict[str, Any]:
    """Transform department entity to response with consistent enrichment."""
    return DepartmentMapper.to_response_dict(department)


def transform_department_entities_to_response(departments: List[Any]) -> List[Dict[str, Any]]:
    """Transform multiple department entities to response list."""
    return [transform_department_entity_to_response(dept) for dept in departments]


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

    transformed = transform_department_entity_to_response(service_result.data)
    return handler.success_response(
        data=transformed,
        message="Department created successfully"
    )


@router.get("/{department_id}", summary="Get department by ID")
async def get_department(
    department_id: UUID,
    _: bool = Depends(PermissionChecker("department.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department by ID.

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

    transformed = transform_department_entity_to_response(service_result.data)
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


@router.get("", summary="List departments")
async def list_departments(
    filters: DepartmentFilters = Depends(),
    _: bool = Depends(PermissionChecker("department.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List departments with pagination.

    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="list_departments",
        account_id=current_user.account_id,
        page=filters.page,
        page_size=filters.page_size,
        search=filters.search,
        is_active=None if filters.is_active is None else filters.is_active,
        parent_id=filters.parent_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )

    # Transform list items using mapper
    mapper_result = DepartmentMapper.to_list_response_dict(
        service_result.data.get("items", []),
        service_result.data.get("pagination", {}).get("total_count", 0)
    )

    # Merge mapper result with pagination info
    response_data = {
        **mapper_result,
        "pagination": service_result.data.get("pagination", {})
    }

    return handler.success_response(
        data=response_data,
        message="Departments retrieved successfully"
    )




@router.get("/hierarchy", summary="Get department hierarchy")
async def get_department_hierarchy(
    _: bool = Depends(PermissionChecker("department.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department hierarchy for the account.

    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="get_department_hierarchy",
        account_id=current_user.account_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HIERARCHY_ERROR"
        )

    departments = transform_department_entities_to_response(service_result.data)
    return handler.success_response(
        data={"departments": departments},
        message="Department hierarchy retrieved successfully"
    )


@router.get("/by-code/{code}", summary="Get department by code")
async def get_department_by_code(
    code: str,
    _: bool = Depends(PermissionChecker("department.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department by code.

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

    transformed = transform_department_entity_to_response(service_result.data)
    return handler.success_response(
        data=transformed,
        message="Department retrieved successfully"
    )
