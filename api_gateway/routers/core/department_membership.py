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
    include_user_details: bool = Query(default=False, description="Include user details"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.member.read"))
) -> DepartmentMembershipListResponse:
    """Get all members of a department"""
    try:
        service = DepartmentMembershipService(session)

        memberships = await service.get_department_members(
            department_id=department_id,
            active_only=active_only,
            include_user_details=include_user_details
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
    _: bool = Depends(PermissionChecker("user.department.read"))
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
    _: bool = Depends(PermissionChecker("department.member.read"))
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
    _: bool = Depends(PermissionChecker("department.member.read"))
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
    _: bool = Depends(PermissionChecker("user.department.read"))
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


# ---------- Department HOD Assignment Endpoints ----------

class AssignHODRequest(BaseModel):
    """Request model for assigning HOD to a department"""
    user_id: UUID = Field(..., description="User to assign as HOD")


class HODAssignmentResponse(BaseModel):
    """Response model for HOD assignment"""
    department_id: UUID
    user_id: UUID
    user_email: str
    user_name: str
    business_role_code: str = "HOD"
    assigned_at: str


@router.post(
    "/departments/{department_id}/assign-hod",
    response_model=HODAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign HOD to department",
    description="Assign a Head of Department (HOD) role to a user for a specific department"
)
async def assign_department_hod(
    department_id: UUID,
    request: AssignHODRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.hod.assign"))
) -> HODAssignmentResponse:
    """Assign HOD to a department via RoleMap"""
    try:
        from core_platform.repositories.core import BusinessRoleRepository, UserRepository, DepartmentRepository
        from core_platform.repositories.playbook import RoleMapRepository
        from core_platform.entities.playbook import RoleMap
        from datetime import datetime

        # Initialize repositories
        business_role_repo = BusinessRoleRepository(session)
        role_map_repo = RoleMapRepository(session)
        user_repo = UserRepository(session)
        department_repo = DepartmentRepository(session)

        # Verify department exists
        department = await department_repo.get_by_id(department_id)
        if not department:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Department {department_id} not found"
            )

        # Verify user exists
        user = await user_repo.get_by_id(request.user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {request.user_id} not found"
            )

        # Find HOD business role
        hod_role = await business_role_repo.find_by_code(
            account_id=current_user.account_id,
            code="HOD",
            playbook_id=None  # Global role
        )

        if not hod_role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="HOD business role not configured. Please configure HOD role first."
            )

        # Check if HOD already assigned to this department
        existing_role_maps = await role_map_repo.find_by_role_and_department(
            business_role_id=hod_role.id,
            department_id=department_id
        )

        # Remove existing HOD assignments for this department (only one HOD per department)
        for existing_map in existing_role_maps:
            existing_map.deleted_at = datetime.utcnow()
            existing_map.deleted_by = current_user.id

        # Create new RoleMap entry
        role_map = RoleMap(
            account_id=current_user.account_id,
            business_role_id=hod_role.id,
            user_id=request.user_id,
            department_id=department_id,
            workspace_id=None,  # Department-scoped, not workspace-scoped
            playbook_id=None,   # Global role
            is_primary=True,
            created_by=current_user.id,
            updated_by=current_user.id
        )

        session.add(role_map)
        await session.commit()
        await session.refresh(role_map)

        return HODAssignmentResponse(
            department_id=department_id,
            user_id=user.id,
            user_email=user.email,
            user_name=user.name or user.email,
            business_role_code="HOD",
            assigned_at=role_map.created_at.isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to assign HOD: {str(e)}"
        )


@router.get(
    "/departments/{department_id}/hod",
    response_model=Optional[HODAssignmentResponse],
    summary="Get department HOD",
    description="Get the current HOD assigned to a department"
)
async def get_department_hod(
    department_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.read"))
) -> Optional[HODAssignmentResponse]:
    """Get current HOD for a department"""
    try:
        from core_platform.repositories.core import BusinessRoleRepository
        from core_platform.repositories.playbook import RoleMapRepository
        from core_platform.repositories.core import UserRepository

        business_role_repo = BusinessRoleRepository(session)
        role_map_repo = RoleMapRepository(session)
        user_repo = UserRepository(session)

        # Find HOD business role
        hod_role = await business_role_repo.find_by_code(
            account_id=current_user.account_id,
            code="HOD",
            playbook_id=None
        )

        if not hod_role:
            return None

        # Find HOD role map for this department
        role_maps = await role_map_repo.find_by_role_and_department(
            business_role_id=hod_role.id,
            department_id=department_id
        )

        if not role_maps:
            return None

        # Get the primary/most recent one
        role_map = role_maps[0]

        # Get user details
        user = await user_repo.get_by_id(role_map.user_id)
        if not user:
            return None

        return HODAssignmentResponse(
            department_id=department_id,
            user_id=user.id,
            user_email=user.email,
            user_name=user.name or user.email,
            business_role_code="HOD",
            assigned_at=role_map.created_at.isoformat()
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get department HOD: {str(e)}"
        )


@router.delete(
    "/departments/{department_id}/hod",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove department HOD",
    description="Remove the HOD assignment from a department"
)
async def remove_department_hod(
    department_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("department.hod.remove"))
):
    """Remove HOD assignment from a department"""
    try:
        from core_platform.repositories.core import BusinessRoleRepository
        from core_platform.repositories.playbook import RoleMapRepository
        from datetime import datetime

        business_role_repo = BusinessRoleRepository(session)
        role_map_repo = RoleMapRepository(session)

        # Find HOD business role
        hod_role = await business_role_repo.find_by_code(
            account_id=current_user.account_id,
            code="HOD",
            playbook_id=None
        )

        if not hod_role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="HOD business role not found"
            )

        # Find and remove HOD role maps for this department
        role_maps = await role_map_repo.find_by_role_and_department(
            business_role_id=hod_role.id,
            department_id=department_id
        )

        if not role_maps:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No HOD assigned to this department"
            )

        # Soft delete all HOD assignments for this department
        for role_map in role_maps:
            role_map.deleted_at = datetime.utcnow()
            role_map.deleted_by = current_user.id

        await session.commit()

    except HTTPException:
        raise
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to remove department HOD: {str(e)}"
        )
