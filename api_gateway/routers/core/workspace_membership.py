"""
Workspace Membership API Router - REST endpoints for user-workspace assignments

Clean architecture implementation:
- Uses WorkspaceMembershipService for business logic
- Follows same pattern as department_membership for consistency
- Includes RBAC permission checks
- Provides comprehensive CRUD operations
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from core_platform.db.async_session import get_async_session
from core_platform.middleware.auth import get_current_user
from core_platform.middleware.permissions import PermissionChecker
from core_platform.models.auth import CurrentUser
from core_platform.services.core.workspace_membership_service import WorkspaceMembershipService
from sqlalchemy.ext.asyncio import AsyncSession


# ---------- Request/Response Models ----------

class WorkspaceMembershipCreateRequest(BaseModel):
    """Request model for creating workspace memberships"""
    user_id: UUID = Field(..., description="User to assign to workspace")
    workspace_id: UUID = Field(..., description="Workspace to assign user to")
    status: str = Field(default="active", description="Membership status")
    attributes: Optional[Dict[str, Any]] = Field(default=None, description="Additional attributes")


class WorkspaceMembershipUpdateRequest(BaseModel):
    """Request model for updating workspace memberships"""
    status: str = Field(..., description="New membership status")


class WorkspaceMembershipResponse(BaseModel):
    """Response model for workspace memberships"""
    workspace_id: UUID
    user_id: UUID
    status: str
    joined_at: str
    created_at: str
    updated_at: str
    created_by: Optional[UUID] = None
    updated_by: Optional[UUID] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)


class WorkspaceMembershipListResponse(BaseModel):
    """Response model for workspace membership lists"""
    items: List[WorkspaceMembershipResponse]
    total: int
    count: int


class BulkAssignmentRequest(BaseModel):
    """Request model for bulk workspace assignments"""
    user_id: UUID = Field(..., description="User to assign to workspaces")
    workspace_ids: List[UUID] = Field(..., description="Workspaces to assign user to")
    status: str = Field(default="active", description="Membership status")
    attributes: Optional[Dict[str, Any]] = Field(default=None, description="Additional attributes")


# ---------- Router Setup ----------

router = APIRouter(prefix="/workspace-memberships", tags=["Workspace Memberships"])


# ---------- Workspace Members Endpoints ----------

@router.post(
    "/workspaces/{workspace_id}/members",
    response_model=WorkspaceMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign user to workspace",
    description="Assign a user to a workspace with specified status"
)
async def assign_user_to_workspace(
    workspace_id: UUID,
    request: WorkspaceMembershipCreateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("workspace.member.assign"))
) -> WorkspaceMembershipResponse:
    """Assign a user to a workspace"""
    try:
        service = WorkspaceMembershipService(session)

        membership = await service.assign_user_to_workspace(
            user_id=request.user_id,
            workspace_id=workspace_id,
            status=request.status,
            created_by=current_user.id,
            **request.attributes or {}
        )

        return WorkspaceMembershipResponse(
            workspace_id=membership.workspace_id,
            user_id=membership.user_id,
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to assign user to workspace: {str(e)}")


@router.get(
    "/workspaces/{workspace_id}/members",
    response_model=WorkspaceMembershipListResponse,
    summary="Get workspace members",
    description="Get all members of a workspace"
)
async def get_workspace_members(
    workspace_id: UUID,
    active_only: bool = Query(default=True, description="Only return active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("workspace.member.read"))
) -> WorkspaceMembershipListResponse:
    """Get all members of a workspace"""
    try:
        service = WorkspaceMembershipService(session)

        memberships = await service.get_workspace_members(
            workspace_id=workspace_id,
            active_only=active_only
        )

        items = [
            WorkspaceMembershipResponse(
                workspace_id=membership.workspace_id,
                user_id=membership.user_id,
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

        return WorkspaceMembershipListResponse(
            items=items,
            total=len(items),
            count=len(items)
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get workspace members: {str(e)}")


@router.delete(
    "/workspaces/{workspace_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove user from workspace",
    description="Remove a user from a workspace"
)
async def remove_user_from_workspace(
    workspace_id: UUID,
    user_id: UUID,
    hard_delete: bool = Query(default=False, description="Permanently delete instead of suspending"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("workspace.member.remove"))
) -> None:
    """Remove a user from a workspace"""
    try:
        service = WorkspaceMembershipService(session)

        success = await service.remove_user_from_workspace(
            user_id=user_id,
            workspace_id=workspace_id,
            hard_delete=hard_delete
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this workspace"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to remove user from workspace: {str(e)}")


# ---------- User Workspaces Endpoints ----------

@router.get(
    "/users/{user_id}/workspaces",
    response_model=WorkspaceMembershipListResponse,
    summary="Get user workspaces",
    description="Get all workspaces a user belongs to"
)
async def get_user_workspaces(
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only return active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("user.workspace.read"))
) -> WorkspaceMembershipListResponse:
    """Get all workspaces a user belongs to"""
    try:
        service = WorkspaceMembershipService(session)

        memberships = await service.get_user_workspaces(
            user_id=user_id,
            active_only=active_only
        )

        items = [
            WorkspaceMembershipResponse(
                workspace_id=membership.workspace_id,
                user_id=membership.user_id,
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

        return WorkspaceMembershipListResponse(
            items=items,
            total=len(items),
            count=len(items)
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get user workspaces: {str(e)}")


# ---------- Membership Management Endpoints ----------

@router.put(
    "/workspaces/{workspace_id}/members/{user_id}",
    response_model=WorkspaceMembershipResponse,
    summary="Update membership status",
    description="Update a user's membership status within a workspace"
)
async def update_membership_status(
    workspace_id: UUID,
    user_id: UUID,
    request: WorkspaceMembershipUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("workspace.member.update"))
) -> WorkspaceMembershipResponse:
    """Update a user's membership status within a workspace"""
    try:
        service = WorkspaceMembershipService(session)

        membership = await service.update_membership_status(
            user_id=user_id,
            workspace_id=workspace_id,
            status=request.status
        )

        if not membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this workspace"
            )

        return WorkspaceMembershipResponse(
            workspace_id=membership.workspace_id,
            user_id=membership.user_id,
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to update membership status: {str(e)}")


# ---------- Bulk Operations ----------

@router.post(
    "/bulk/assign",
    response_model=List[WorkspaceMembershipResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk assign user to workspaces",
    description="Assign a user to multiple workspaces at once"
)
async def bulk_assign_user_to_workspaces(
    request: BulkAssignmentRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("workspace.member.assign"))
) -> List[WorkspaceMembershipResponse]:
    """Assign a user to multiple workspaces"""
    try:
        service = WorkspaceMembershipService(session)

        memberships = await service.assign_user_to_multiple_workspaces(
            user_id=request.user_id,
            workspace_ids=request.workspace_ids,
            status=request.status,
            created_by=current_user.id,
            **request.attributes or {}
        )

        return [
            WorkspaceMembershipResponse(
                workspace_id=membership.workspace_id,
                user_id=membership.user_id,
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to bulk assign user to workspaces: {str(e)}")


# ---------- Validation Endpoints ----------

@router.get(
    "/workspaces/{workspace_id}/members/{user_id}/check",
    summary="Check user workspace membership",
    description="Check if a user is a member of a workspace"
)
async def check_user_workspace_membership(
    workspace_id: UUID,
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only check active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("workspace.member.read"))
) -> Dict[str, Any]:
    """Check if a user is a member of a workspace"""
    try:
        service = WorkspaceMembershipService(session)

        is_member = await service.is_user_in_workspace(
            user_id=user_id,
            workspace_id=workspace_id,
            active_only=active_only
        )

        status_value = None
        if is_member:
            status_value = await service.get_membership_status(
                user_id=user_id,
                workspace_id=workspace_id
            )

        return {
            "is_member": is_member,
            "status": status_value,
            "workspace_id": str(workspace_id),
            "user_id": str(user_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to check user workspace membership: {str(e)}")


# ---------- Count Endpoints ----------

@router.get(
    "/workspaces/{workspace_id}/members/count",
    summary="Get workspace member count",
    description="Get the number of members in a workspace"
)
async def get_workspace_member_count(
    workspace_id: UUID,
    active_only: bool = Query(default=True, description="Only count active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("workspace.member.read"))
) -> Dict[str, int]:
    """Get the number of members in a workspace"""
    try:
        service = WorkspaceMembershipService(session)

        count = await service.get_workspace_member_count(
            workspace_id=workspace_id,
            active_only=active_only
        )

        return {
            "count": count,
            "workspace_id": str(workspace_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get workspace member count: {str(e)}")


@router.get(
    "/users/{user_id}/workspaces/count",
    summary="Get user workspace count",
    description="Get the number of workspaces a user belongs to"
)
async def get_user_workspace_count(
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only count active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("user.workspace.read"))
) -> Dict[str, int]:
    """Get the number of workspaces a user belongs to"""
    try:
        service = WorkspaceMembershipService(session)

        count = await service.get_user_workspace_count(
            user_id=user_id,
            active_only=active_only
        )

        return {
            "count": count,
            "user_id": str(user_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get user workspace count: {str(e)}")

