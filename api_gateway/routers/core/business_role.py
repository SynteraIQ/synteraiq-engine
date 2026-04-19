"""
BusinessRole & RoleMap Router - Clean Architecture

Dynamic role management with playbook support.
"""

import logging
from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.playbook import BusinessRoleMapper, RoleMapMapper
from core_platform.repositories.core import BusinessRoleRepository
from core_platform.repositories.playbook import RoleMapRepository
from core_platform.repositories.core import UserRepository
from core_platform.services.core.user_assignability import require_active_user_for_assignment
from core_platform.services.playbook import RoleResolverService
from api_gateway.utils.pagination_helper import build_paginated_response
from api_gateway.contracts.v1.finance.capex.cross_utilization import (
    BusinessRoleCreateRequest,
    BusinessRoleUpdateRequest,
    BusinessRoleResponse,
    RoleMapCreateRequest,
    RoleMapUpdateRequest,
    RoleMapResponse,
    RoleResolveRequest,
    RoleResolveResponse
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/business-roles", tags=["Business Roles"])
role_map_router = APIRouter(prefix="/role-maps", tags=["Role Maps"])


# ============================================================================
# Business Role Endpoints
# ============================================================================

@router.post("", summary="Create business role")
async def create_business_role(
    request_body: BusinessRoleCreateRequest,
    _: bool = Depends(PermissionChecker("core.business_role.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new business role.

    Requires permission: core.business_role.create
    """
    handler = ServiceHandler(session, current_user)

    repo = BusinessRoleRepository(session)

    # Check if role code already exists
    existing = await repo.find_by_code(
        account_id=current_user.account_id,
        code=request_body.code,
        playbook_id=request_body.playbook_id
    )

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Role code '{request_body.code}' already exists for this playbook"
        )

    role = await repo.create(
        account_id=current_user.account_id,
        created_by=current_user.id,
        **request_body.to_service_dict(),
    )

    # Commit is handled by FastAPI's session lifecycle
    # No manual commit needed in router!

    response = BusinessRoleMapper.to_response(role)
    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Business role created successfully"
    )


@router.get("", summary="List business roles")
async def list_business_roles(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    playbook_id: Optional[UUID] = Query(None, description="Filter by playbook"),
    scope: Optional[str] = Query(None, description="Filter by scope (account, workspace, department)"),
    search: Optional[str] = Query(None, description="Search by name or code"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List all business roles for the account with pagination.

    Supports:
    - Database-level pagination for efficiency
    - Filter by playbook, scope
    - Text search by name or code

    Requires permission: core.business_role.read
    """
    handler = ServiceHandler(session, current_user)

    repo = BusinessRoleRepository(session)

    # Get paginated roles with database-level pagination
    roles, total, total_pages = await repo.list_by_account_with_pagination(
        account_id=current_user.account_id,
        page=page,
        page_size=page_size,
        playbook_id=playbook_id,
        scope=scope,
        search=search
    )

    response_list = BusinessRoleMapper.to_list(roles)
    items = [r.model_dump(mode='json') for r in response_list]

    return build_paginated_response(
        handler=handler,
        data=items,
        message=f"Retrieved {len(roles)} business roles",
        page=page,
        page_size=page_size,
        total=total,
        filters_applied={
            "playbook_id": str(playbook_id) if playbook_id else None,
            "scope": scope,
            "search": search
        }
    )


@router.get("/{role_id}", summary="Get business role")
async def get_business_role(
    role_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get business role by ID.

    Requires permission: core.business_role.read
    """
    handler = ServiceHandler(session, current_user)

    repo = BusinessRoleRepository(session)
    role = await repo.get_by_id(role_id)

    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business role not found"
        )

    response = BusinessRoleMapper.to_response(role)
    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Role retrieved successfully"
    )


@router.put("/{role_id}", summary="Update business role")
async def update_business_role(
    role_id: UUID,
    request_body: BusinessRoleUpdateRequest,
    _: bool = Depends(PermissionChecker("core.business_role.update")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Update a business role.

    Requires permission: core.business_role.update
    """
    handler = ServiceHandler(session, current_user)

    repo = BusinessRoleRepository(session)
    role = await repo.get_by_id(role_id)

    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business role not found"
        )

    update_data = request_body.to_service_dict(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )

    role = await repo.update(role_id, **update_data)
    # Commit handled by session lifecycle

    response = BusinessRoleMapper.to_response(role)
    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Role updated successfully"
    )


@router.delete("/{role_id}", summary="Delete business role")
async def delete_business_role(
    role_id: UUID,
    _: bool = Depends(PermissionChecker("core.business_role.delete")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Delete a business role.

    Requires permission: core.business_role.delete
    """
    handler = ServiceHandler(session, current_user)

    repo = BusinessRoleRepository(session)
    await repo.delete_by_id(role_id, soft=True, current_user_id=current_user.id)
    # Commit handled by session lifecycle

    return handler.success_response(
        data={"id": str(role_id)},
        message="Role deleted successfully"
    )


# ============================================================================
# Role Map Endpoints
# ============================================================================

@role_map_router.post("", summary="Create role mapping")
async def create_role_mapping(
    request_body: RoleMapCreateRequest,
    _: bool = Depends(PermissionChecker("core.business_role.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Assign a business role to a user.

    Requires permission: core.business_role.create
    """
    handler = ServiceHandler(session, current_user)

    data = request_body.to_service_dict()
    uid = data.get("user_id") or getattr(request_body, "user_id", None)
    if uid:
        try:
            u = await UserRepository(session).get_by_id(uid)
            require_active_user_for_assignment(u)
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e

    repo = RoleMapRepository(session)
    role_map = await repo.create(
        account_id=current_user.account_id,
        created_by=current_user.id,
        **data,
    )

    # Commit handled by session lifecycle

    response = RoleMapMapper.to_response(role_map)
    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Role assigned successfully"
    )


@role_map_router.get("/role/{business_role_id}", summary="Get role's users")
async def get_role_users(
    business_role_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get all users assigned to a business role.

    Requires permission: core.business_role.read
    """
    handler = ServiceHandler(session, current_user)

    repo = RoleMapRepository(session)
    role_maps = await repo.find_by_business_role(business_role_id)

    response_list = RoleMapMapper.to_list(role_maps)

    return handler.success_response(
        data={
            'items': [r.model_dump(mode='json') for r in response_list]
        },
        message=f"Retrieved {len(role_maps)} assignments"
    )


@role_map_router.get("/user/{user_id}", summary="Get user's roles")
async def get_user_roles(
    user_id: UUID,
    playbook_id: Optional[UUID] = None,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get all roles assigned to a user.

    Requires permission: core.business_role.read
    """
    handler = ServiceHandler(session, current_user)

    resolver = RoleResolverService(session)
    roles = await resolver.get_user_roles(
        user_id=user_id,
        account_id=current_user.account_id,
        playbook_id=playbook_id
    )

    return handler.success_response(
        data=roles,
        message=f"Retrieved {len(roles)} roles"
    )


@role_map_router.post("/resolve", summary="Resolve role to user")
async def resolve_role(
    request_body: RoleResolveRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Resolve a role code to a user based on context.

    Requires permission: core.business_role.read
    """
    handler = ServiceHandler(session, current_user)

    resolver = RoleResolverService(session)
    user = await resolver.resolve_role(
        account_id=current_user.account_id,
        role_code=request_body.role_code,
        workspace_id=request_body.workspace_id,
        department_id=request_body.department_id,
        playbook_id=request_body.playbook_id
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Could not resolve role '{request_body.role_code}' with provided context"
        )

    response = RoleResolveResponse(
        role_code=request_body.role_code,
        user_id=user.id,
        user_name=user.name,
        user_email=user.email,
        context={
            "workspace_id": request_body.workspace_id,
            "department_id": request_body.department_id,
            "playbook_id": request_body.playbook_id
        }
    )

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Role resolved successfully"
    )


@role_map_router.delete("/{role_map_id}", summary="Delete role mapping")
async def delete_role_mapping(
    role_map_id: UUID,
    _: bool = Depends(PermissionChecker("core.business_role.delete")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Remove a role assignment.

    Requires permission: core.business_role.delete
    """
    handler = ServiceHandler(session, current_user)

    repo = RoleMapRepository(session)
    await repo.delete_by_id(role_map_id, soft=True, current_user_id=current_user.id)
    # Commit handled by session lifecycle

    return handler.success_response(
        data={"id": str(role_map_id)},
        message="Role assignment removed successfully"
    )

