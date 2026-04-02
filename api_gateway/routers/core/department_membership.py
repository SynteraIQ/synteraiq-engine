"""
Department Membership API Router - REST endpoints for user-department assignments

Clean architecture implementation:
- Uses DepartmentMembershipService for business logic
- Follows FastAPI patterns with proper error handling
- Includes RBAC permission checks
- Provides comprehensive CRUD operations
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.services.core.department_membership_service import DepartmentMembershipService
from sqlalchemy.ext.asyncio import AsyncSession


# ---------- Request/Response Models ----------

class DepartmentMembershipCreateRequest(BaseModel):
    """Request model for creating department memberships"""
    user_id: UUID = Field(..., description="User to assign to department")
    department_id: UUID = Field(..., description="Department to assign user to")
    role: str = Field(default="member", description="Role within department")
    status: str = Field(default="active", description="Membership status")
    attributes: Optional[Dict[str, Any]] = Field(default=None, description="Additional attributes")


class DepartmentMembershipUpdateRequest(BaseModel):
    """Request model for updating department memberships"""
    role: Optional[str] = Field(None, description="New role within department")
    status: Optional[str] = Field(None, description="New membership status")
    attributes: Optional[Dict[str, Any]] = Field(None, description="Additional attributes")


class MemberUserResponse(BaseModel):
    """Embedded user details for membership responses"""
    id: UUID
    email: Optional[str] = None
    full_name: Optional[str] = None


class DepartmentMembershipResponse(BaseModel):
    """Response model for department memberships"""
    department_id: UUID
    user_id: UUID
    role: str
    status: str
    joined_at: str
    created_at: str
    updated_at: str
    created_by: Optional[UUID] = None
    updated_by: Optional[UUID] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)
    user: Optional[MemberUserResponse] = None


class DepartmentMembershipListResponse(BaseModel):
    """Response model for department membership lists"""
    items: List[DepartmentMembershipResponse]
    total: int
    count: int


class BulkAssignmentRequest(BaseModel):
    """Request model for bulk department assignments"""
    user_id: UUID = Field(..., description="User to assign to departments")
    department_ids: List[UUID] = Field(..., description="Departments to assign user to")
    role: str = Field(default="member", description="Role within departments")
    status: str = Field(default="active", description="Membership status")
    attributes: Optional[Dict[str, Any]] = Field(default=None, description="Additional attributes")


# ---------- Router Setup ----------

router = APIRouter(prefix="/department-memberships", tags=["Department Memberships"])


# ---------- Department Members Endpoints ----------

@router.post(
    "/departments/{department_id}/members",
    response_model=DepartmentMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign user to department",
    description="Assign a user to a department with specified role and status"
)
async def assign_user_to_department(
    department_id: UUID,
    request: DepartmentMembershipCreateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.member.assign"))
) -> DepartmentMembershipResponse:
    """Assign a user to a department"""
    try:
        service = DepartmentMembershipService(session)

        membership = await service.assign_user_to_department(
            user_id=request.user_id,
            department_id=department_id,
            role=request.role,
            status=request.status,
            created_by=current_user.id,
            **request.attributes or {}
        )

        return DepartmentMembershipResponse(
            department_id=membership.department_id,
            user_id=membership.user_id,
            role=membership.role,
            status=membership.status,
            joined_at=membership.joined_at.isoformat(),
            created_at=membership.created_at.isoformat(),
            updated_at=membership.updated_at.isoformat(),
            created_by=membership.created_by,
            updated_by=membership.updated_by,
            attributes=membership.attributes or {}
        )

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to assign user to department: {str(e)}")


@router.get(
    "/departments/{department_id}/members",
    response_model=DepartmentMembershipListResponse,
    summary="Get department members",
    description="Get all members of a department"
)
async def get_department_members(
    department_id: UUID,
    active_only: bool = Query(default=True, description="Only return active memberships"),
    include_user_details: bool = Query(default=True, description="Include user details"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> DepartmentMembershipListResponse:
    """Get all members of a department"""
    try:
        service = DepartmentMembershipService(session)

        memberships = await service.get_department_members(
            department_id=department_id,
            active_only=active_only,
            include_user_details=include_user_details
        )

        items = []
        for membership in memberships:
            user_info = None
            if include_user_details and membership.user:
                u = membership.user
                full_name = (
                    f"{u.first_name} {u.last_name}".strip()
                    if u.first_name or u.last_name
                    else u.email
                )
                user_info = MemberUserResponse(
                    id=u.id,
                    email=u.email,
                    full_name=full_name or None,
                )
            items.append(
                DepartmentMembershipResponse(
                    department_id=membership.department_id,
                    user_id=membership.user_id,
                    role=membership.role,
                    status=membership.status,
                    joined_at=membership.joined_at.isoformat(),
                    created_at=membership.created_at.isoformat(),
                    updated_at=membership.updated_at.isoformat(),
                    created_by=membership.created_by,
                    updated_by=membership.updated_by,
                    attributes=membership.attributes or {},
                    user=user_info,
                )
            )

        return DepartmentMembershipListResponse(
            items=items,
            total=len(items),
            count=len(items)
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get department members: {str(e)}")


@router.delete(
    "/departments/{department_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove user from department",
    description="Remove a user from a department"
)
async def remove_user_from_department(
    department_id: UUID,
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.member.remove"))
):
    """Remove a user from a department"""
    try:
        service = DepartmentMembershipService(session)

        success = await service.remove_user_from_department(
            user_id=user_id,
            department_id=department_id
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this department"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to remove user from department: {str(e)}")


# ---------- User Departments Endpoints ----------

@router.get(
    "/users/{user_id}/departments",
    response_model=DepartmentMembershipListResponse,
    summary="Get user departments",
    description="Get all departments a user belongs to"
)
async def get_user_departments(
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only return active memberships"),
    include_department_details: bool = Query(default=False, description="Include department details"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> DepartmentMembershipListResponse:
    """Get all departments a user belongs to"""
    try:
        service = DepartmentMembershipService(session)

        memberships = await service.get_user_departments(
            user_id=user_id,
            active_only=active_only,
            include_department_details=include_department_details
        )

        items = [
            DepartmentMembershipResponse(
                department_id=membership.department_id,
                user_id=membership.user_id,
                role=membership.role,
                status=membership.status,
                joined_at=membership.joined_at.isoformat(),
                created_at=membership.created_at.isoformat(),
                updated_at=membership.updated_at.isoformat(),
                created_by=membership.created_by,
                updated_by=membership.updated_by,
                attributes=membership.attributes or {}
            )
            for membership in memberships
        ]

        return DepartmentMembershipListResponse(
            items=items,
            total=len(items),
            count=len(items)
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get user departments: {str(e)}")


# ---------- Membership Management Endpoints ----------

@router.put(
    "/departments/{department_id}/members/{user_id}",
    response_model=DepartmentMembershipResponse,
    summary="Update user department role",
    description="Update a user's role within a department"
)
async def update_user_department_role(
    department_id: UUID,
    user_id: UUID,
    request: DepartmentMembershipUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.member.update"))
) -> DepartmentMembershipResponse:
    """Update a user's role within a department"""
    try:
        service = DepartmentMembershipService(session)

        membership = await service.update_user_department_role(
            user_id=user_id,
            department_id=department_id,
            role=request.role or "member",
            status=request.status,
            updated_by=current_user.id,
            **request.attributes or {}
        )

        if not membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this department"
            )

        return DepartmentMembershipResponse(
            department_id=membership.department_id,
            user_id=membership.user_id,
            role=membership.role,
            status=membership.status,
            joined_at=membership.joined_at.isoformat(),
            created_at=membership.created_at.isoformat(),
            updated_at=membership.updated_at.isoformat(),
            created_by=membership.created_by,
            updated_by=membership.updated_by,
            attributes=membership.attributes or {}
        )

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to update user department role: {str(e)}")


# ---------- Bulk Operations ----------

@router.post(
    "/bulk/assign",
    response_model=List[DepartmentMembershipResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk assign user to departments",
    description="Assign a user to multiple departments at once"
)
async def bulk_assign_user_to_departments(
    request: BulkAssignmentRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.member.assign"))
) -> List[DepartmentMembershipResponse]:
    """Assign a user to multiple departments"""
    try:
        service = DepartmentMembershipService(session)

        memberships = await service.assign_user_to_multiple_departments(
            user_id=request.user_id,
            department_ids=request.department_ids,
            role=request.role,
            status=request.status,
            created_by=current_user.id,
            **request.attributes or {}
        )

        return [
            DepartmentMembershipResponse(
                department_id=membership.department_id,
                user_id=membership.user_id,
                role=membership.role,
                status=membership.status,
                joined_at=membership.joined_at.isoformat(),
                created_at=membership.created_at.isoformat(),
                updated_at=membership.updated_at.isoformat(),
                created_by=membership.created_by,
                updated_by=membership.updated_by,
                attributes=membership.attributes or {}
            )
            for membership in memberships
        ]

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to bulk assign user to departments: {str(e)}")


# ---------- Validation Endpoints ----------

@router.get(
    "/departments/{department_id}/members/{user_id}/check",
    summary="Check user department membership",
    description="Check if a user is a member of a department"
)
async def check_user_department_membership(
    department_id: UUID,
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only check active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """Check if a user is a member of a department"""
    try:
        service = DepartmentMembershipService(session)

        is_member = await service.is_user_in_department(
            user_id=user_id,
            department_id=department_id,
            active_only=active_only
        )

        role = None
        if is_member:
            role = await service.get_user_department_role(
                user_id=user_id,
                department_id=department_id
            )

        return {
            "is_member": is_member,
            "role": role,
            "department_id": str(department_id),
            "user_id": str(user_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to check user department membership: {str(e)}")


# ---------- Count Endpoints ----------

@router.get(
    "/departments/{department_id}/members/count",
    summary="Get department member count",
    description="Get the number of members in a department"
)
async def get_department_member_count(
    department_id: UUID,
    active_only: bool = Query(default=True, description="Only count active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, int]:
    """Get the number of members in a department"""
    try:
        service = DepartmentMembershipService(session)

        count = await service.get_department_member_count(
            department_id=department_id,
            active_only=active_only
        )

        return {
            "count": count,
            "department_id": str(department_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get department member count: {str(e)}")


@router.get(
    "/users/{user_id}/departments/count",
    summary="Get user department count",
    description="Get the number of departments a user belongs to"
)
async def get_user_department_count(
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only count active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, int]:
    """Get the number of departments a user belongs to"""
    try:
        service = DepartmentMembershipService(session)

        count = await service.get_user_department_count(
            user_id=user_id,
            active_only=active_only
        )

        return {
            "count": count,
            "user_id": str(user_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get user department count: {str(e)}")
