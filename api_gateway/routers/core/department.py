"""
Department Router - Clean Architecture

Uses Pydantic models for request validation to generate proper Swagger documentation.
All database operations through service layer.
No business logic in router.
"""

import logging
from typing import Dict, Any, Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.core.department import DepartmentMapper
from core_platform.services.core.department_service import DepartmentService
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/departments", tags=["Departments"])


# ============================================================================
# Request/Response Models
# ============================================================================

class CreateDepartmentRequest(BaseModel):
    """Request model for creating a department"""
    name: str = Field(..., description="Department name")
    code: Optional[str] = Field(None, description="Department code (auto-generated if not provided)")
    description: Optional[str] = Field(None, description="Department description")
    parent_id: Optional[UUID] = Field(None, description="Parent department ID for hierarchy")
    manager_id: Optional[UUID] = Field(None, description="Department manager user ID")
    cost_center: Optional[str] = Field(None, description="Cost center code")
    annual_budget: Optional[str] = Field(None, description="Annual budget allocation")
    currency: str = Field("USD", description="Currency code")
    email: Optional[str] = Field(None, description="Department contact email")
    phone: Optional[str] = Field(None, description="Department contact phone")
    location: Optional[str] = Field(None, description="Physical location")


class UpdateDepartmentRequest(BaseModel):
    """Request model for updating a department"""
    name: Optional[str] = Field(None, description="Department name")
    description: Optional[str] = Field(None, description="Department description")
    parent_id: Optional[UUID] = Field(None, description="Parent department ID")
    manager_id: Optional[UUID] = Field(None, description="Department manager user ID")
    cost_center: Optional[str] = Field(None, description="Cost center code")
    annual_budget: Optional[str] = Field(None, description="Annual budget allocation")
    currency: Optional[str] = Field(None, description="Currency code")
    email: Optional[str] = Field(None, description="Department contact email")
    phone: Optional[str] = Field(None, description="Department contact phone")
    location: Optional[str] = Field(None, description="Physical location")
    is_active: Optional[bool] = Field(None, description="Whether department is active")


class MoveDepartmentRequest(BaseModel):
    """Request model for moving a department in hierarchy"""
    new_parent_id: Optional[UUID] = Field(None, description="New parent department ID (None for root)")


# ============================================================================
# Department CRUD Endpoints
# ============================================================================

@router.post("", summary="Create department")
async def create_department(
    request_body: CreateDepartmentRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new department.
    
    Requires permission: department.create
    """
    handler = ServiceHandler(session, current_user)
    
    # Prepare service data
    service_data = {
        **request_body.model_dump(exclude_unset=True),
        "account_id": current_user.account_id,
        "user_id": current_user.id
    }
    
    result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="create",
        **service_data
    )
    
    # Transform using mapper
    if result.success and result.data:
        result.data = DepartmentMapper.to_department_response(result.data)
    
    return handler.handle_service_result(result)


@router.get("/{department_id}", summary="Get department by ID")
async def get_department(
    department_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department by ID.
    
    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="get",
        department_id=department_id,
        account_id=current_user.account_id
    )
    
    # Transform using mapper
    if result.success and result.data:
        result.data = DepartmentMapper.to_department_response(result.data)
    
    return handler.handle_service_result(result)


@router.put("/{department_id}", summary="Update department")
async def update_department(
    department_id: UUID,
    request_body: UpdateDepartmentRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Update a department.
    
    Requires permission: department.update
    """
    handler = ServiceHandler(session, current_user)
    
    # Prepare update data
    update_data = request_body.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )
    
    service_data = {
        "department_id": department_id,
        "account_id": current_user.account_id,
        "user_id": current_user.id,
        **update_data
    }
    
    result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="update",
        **service_data
    )
    
    # Transform using mapper
    if result.success and result.data:
        result.data = DepartmentMapper.to_department_response(result.data)
    
    return handler.handle_service_result(result)


@router.delete("/{department_id}", summary="Delete department")
async def delete_department(
    department_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Soft delete a department.
    
    Requires permission: department.delete
    """
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="delete",
        department_id=department_id,
        account_id=current_user.account_id,
        user_id=current_user.id
    )
    
    return handler.handle_service_result(result)


@router.get("", summary="List departments")
async def list_departments(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search term"),
    parent_id: Optional[UUID] = Query(None, description="Filter by parent department"),
    include_inactive: bool = Query(False, description="Include inactive departments"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List departments with pagination.
    
    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="list",
        account_id=current_user.account_id,
        page=page,
        page_size=page_size,
        search=search,
        parent_id=parent_id,
        include_inactive=include_inactive
    )
    
    # Transform list using mapper
    if result.success and result.data and "items" in result.data:
        result.data["items"] = DepartmentMapper.to_list_response(result.data["items"])
    
    return handler.handle_service_result(result)


# ============================================================================
# Hierarchy Management Endpoints
# ============================================================================

@router.get("/tree", summary="Get department hierarchy tree")
async def get_department_tree(
    parent_id: Optional[UUID] = Query(None, description="Parent to start from (None for roots)"),
    include_inactive: bool = Query(False, description="Include inactive departments"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get hierarchical department tree.
    
    Returns departments in a nested tree structure.
    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)
    
    service = DepartmentService(session)
    result = await service.get_department_tree(
        account_id=current_user.account_id,
        parent_id=parent_id,
        include_inactive=include_inactive
    )
    
    # Transform tree using mapper
    if result.success and result.data:
        transformed_data = DepartmentMapper.to_tree_response(result.data)
        return handler.success_response(
            data=transformed_data,
            message=result.message,
            metadata=result.metadata
        )
    
    return handler.handle_service_result(result)


@router.get("/{department_id}/children", summary="Get department children")
async def get_department_children(
    department_id: UUID,
    recursive: bool = Query(False, description="Get all descendants recursively"),
    include_inactive: bool = Query(False, description="Include inactive departments"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get children of a department.
    
    - Set recursive=true to get all descendants
    - Set recursive=false to get only immediate children
    
    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)
    
    service = DepartmentService(session)
    result = await service.get_department_children(
        department_id=department_id,
        account_id=current_user.account_id,
        include_inactive=include_inactive,
        recursive=recursive
    )
    
    # Transform children using mapper
    if result.success and result.data:
        transformed_data = DepartmentMapper.to_children_response(result.data, recursive)
        return handler.success_response(
            data=transformed_data,
            message=result.message,
            metadata=result.metadata
        )
    
    return handler.handle_service_result(result)


@router.put("/{department_id}/move", summary="Move department in hierarchy")
async def move_department(
    department_id: UUID,
    request_body: MoveDepartmentRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Move a department to a new parent in the hierarchy.
    
    - Set new_parent_id to move under another department
    - Set new_parent_id to null to move to root level
    - Validates against circular references
    
    Requires permission: department.update
    """
    handler = ServiceHandler(session, current_user)
    
    service = DepartmentService(session)
    result = await service.move_department(
        department_id=department_id,
        new_parent_id=request_body.new_parent_id,
        account_id=current_user.account_id,
        user_id=current_user.id
    )
    
    # Transform move result using mapper
    if result.success and result.data:
        transformed_data = DepartmentMapper.to_move_response(result.data)
        return handler.success_response(
            data=transformed_data,
            message=result.message,
            metadata=result.metadata
        )
    
    return handler.handle_service_result(result)


@router.get("/by-code/{code}", summary="Get department by code")
async def get_department_by_code(
    code: str,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department by code.
    
    Department codes are unique within an account.
    Requires permission: department.read
    """
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=DepartmentService,
        method_name="get_by_code",
        account_id=current_user.account_id,
        code=code
    )
    
    # Transform using mapper
    if result.success and result.data:
        result.data = DepartmentMapper.to_department_response(result.data)
    
    return handler.handle_service_result(result)