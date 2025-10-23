"""
Account Membership API Router - REST endpoints for user-account assignments

Clean architecture implementation:
- Uses AccountMembershipService for business logic
- Follows same pattern as department_membership and workspace_membership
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
from core_platform.services.core.account_membership_service import AccountMembershipService
from sqlalchemy.ext.asyncio import AsyncSession


# ---------- Request/Response Models ----------

class AccountMembershipCreateRequest(BaseModel):
    """Request model for creating account memberships"""
    user_id: UUID = Field(..., description="User to assign to account")
    account_id: UUID = Field(..., description="Account to assign user to")
    role_hint: str = Field(default="member", description="Role hint (owner, admin, member, viewer)")
    status: str = Field(default="active", description="Membership status")
    attributes: Optional[Dict[str, Any]] = Field(default=None, description="Additional attributes")


class AccountMembershipUpdateRequest(BaseModel):
    """Request model for updating account memberships"""
    role_hint: Optional[str] = Field(None, description="New role hint")
    status: Optional[str] = Field(None, description="New membership status")


class AccountMembershipResponse(BaseModel):
    """Response model for account memberships"""
    id: UUID
    account_id: UUID
    user_id: UUID
    role_hint: str
    status: str
    username: Optional[str] = None
    display_name_override: Optional[str] = None
    created_at: str
    updated_at: str
    created_by: Optional[UUID] = None
    updated_by: Optional[UUID] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)


class AccountMembershipListResponse(BaseModel):
    """Response model for account membership lists"""
    items: List[AccountMembershipResponse]
    total: int
    count: int


# ---------- Router Setup ----------

router = APIRouter(prefix="/account-memberships", tags=["Account Memberships"])


# ---------- Account Members Endpoints ----------

@router.post(
    "/accounts/{account_id}/members",
    response_model=AccountMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign user to account",
    description="Assign a user to an account with specified role and status"
)
async def assign_user_to_account(
    account_id: UUID,
    request: AccountMembershipCreateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("account.member.assign"))
) -> AccountMembershipResponse:
    """Assign a user to an account"""
    try:
        service = AccountMembershipService(session)

        membership = await service.assign_user_to_account(
            user_id=request.user_id,
            account_id=account_id,
            role_hint=request.role_hint,
            status=request.status,
            created_by=current_user.id,
            **request.attributes or {}
        )

        return AccountMembershipResponse(
            id=membership.id,
            account_id=membership.account_id,
            user_id=membership.user_id,
            role_hint=membership.role_hint,
            status=membership.status,
            username=membership.username,
            display_name_override=membership.display_name_override,
            created_at=membership.created_at.isoformat(),
            updated_at=membership.updated_at.isoformat(),
            created_by=membership.created_by,
            updated_by=membership.updated_by,
            attributes=membership.attributes or {}
        )

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to assign user to account: {str(e)}")


@router.get(
    "/accounts/{account_id}/members",
    response_model=AccountMembershipListResponse,
    summary="Get account members",
    description="Get all members of an account"
)
async def get_account_members(
    account_id: UUID,
    active_only: bool = Query(default=True, description="Only return active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("account.member.read"))
) -> AccountMembershipListResponse:
    """Get all members of an account"""
    try:
        service = AccountMembershipService(session)

        memberships = await service.get_account_members(
            account_id=account_id,
            active_only=active_only
        )

        items = [
            AccountMembershipResponse(
                id=membership.id,
                account_id=membership.account_id,
                user_id=membership.user_id,
                role_hint=membership.role_hint,
                status=membership.status,
                username=membership.username,
                display_name_override=membership.display_name_override,
                created_at=membership.created_at.isoformat(),
                updated_at=membership.updated_at.isoformat(),
                created_by=membership.created_by,
                updated_by=membership.updated_by,
                attributes=membership.attributes or {}
            )
            for membership in memberships
        ]

        return AccountMembershipListResponse(
            items=items,
            total=len(items),
            count=len(items)
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get account members: {str(e)}")


@router.delete(
    "/accounts/{account_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove user from account",
    description="Remove a user from an account"
)
async def remove_user_from_account(
    account_id: UUID,
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("account.member.remove"))
) -> None:
    """Remove a user from an account"""
    try:
        service = AccountMembershipService(session)

        success = await service.remove_user_from_account(
            user_id=user_id,
            account_id=account_id
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this account"
            )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to remove user from account: {str(e)}")


# ---------- User Accounts Endpoints ----------

@router.get(
    "/users/{user_id}/accounts",
    response_model=AccountMembershipListResponse,
    summary="Get user accounts",
    description="Get all accounts a user belongs to"
)
async def get_user_accounts(
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only return active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("user.account.read"))
) -> AccountMembershipListResponse:
    """Get all accounts a user belongs to"""
    try:
        service = AccountMembershipService(session)

        memberships = await service.get_user_accounts(
            user_id=user_id,
            active_only=active_only
        )

        items = [
            AccountMembershipResponse(
                id=membership.id,
                account_id=membership.account_id,
                user_id=membership.user_id,
                role_hint=membership.role_hint,
                status=membership.status,
                username=membership.username,
                display_name_override=membership.display_name_override,
                created_at=membership.created_at.isoformat(),
                updated_at=membership.updated_at.isoformat(),
                created_by=membership.created_by,
                updated_by=membership.updated_by,
                attributes=membership.attributes or {}
            )
            for membership in memberships
        ]

        return AccountMembershipListResponse(
            items=items,
            total=len(items),
            count=len(items)
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get user accounts: {str(e)}")


# ---------- Membership Management Endpoints ----------

@router.put(
    "/accounts/{account_id}/members/{user_id}",
    response_model=AccountMembershipResponse,
    summary="Update membership role",
    description="Update a user's role within an account"
)
async def update_membership_role(
    account_id: UUID,
    user_id: UUID,
    request: AccountMembershipUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("account.member.update"))
) -> AccountMembershipResponse:
    """Update a user's role within an account"""
    try:
        service = AccountMembershipService(session)

        if not request.role_hint:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="role_hint is required"
            )

        membership = await service.update_membership_role(
            user_id=user_id,
            account_id=account_id,
            role_hint=request.role_hint,
            status=request.status,
            updated_by=current_user.id
        )

        if not membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this account"
            )

        return AccountMembershipResponse(
            id=membership.id,
            account_id=membership.account_id,
            user_id=membership.user_id,
            role_hint=membership.role_hint,
            status=membership.status,
            username=membership.username,
            display_name_override=membership.display_name_override,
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to update membership role: {str(e)}")


# ---------- Validation Endpoints ----------

@router.get(
    "/accounts/{account_id}/members/{user_id}/check",
    summary="Check user account membership",
    description="Check if a user is a member of an account"
)
async def check_user_account_membership(
    account_id: UUID,
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only check active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("account.member.read"))
) -> Dict[str, Any]:
    """Check if a user is a member of an account"""
    try:
        service = AccountMembershipService(session)

        is_member = await service.is_user_in_account(
            user_id=user_id,
            account_id=account_id,
            active_only=active_only
        )

        role = None
        if is_member:
            role = await service.get_user_role(
                user_id=user_id,
                account_id=account_id
            )

        return {
            "is_member": is_member,
            "role": role,
            "account_id": str(account_id),
            "user_id": str(user_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to check user account membership: {str(e)}")


# ---------- Count Endpoints ----------

@router.get(
    "/accounts/{account_id}/members/count",
    summary="Get account member count",
    description="Get the number of members in an account"
)
async def get_account_member_count(
    account_id: UUID,
    active_only: bool = Query(default=True, description="Only count active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("account.member.read"))
) -> Dict[str, int]:
    """Get the number of members in an account"""
    try:
        service = AccountMembershipService(session)

        count = await service.get_account_member_count(
            account_id=account_id,
            active_only=active_only
        )

        return {
            "count": count,
            "account_id": str(account_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get account member count: {str(e)}")


@router.get(
    "/users/{user_id}/accounts/count",
    summary="Get user account count",
    description="Get the number of accounts a user belongs to"
)
async def get_user_account_count(
    user_id: UUID,
    active_only: bool = Query(default=True, description="Only count active memberships"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("user.account.read"))
) -> Dict[str, int]:
    """Get the number of accounts a user belongs to"""
    try:
        service = AccountMembershipService(session)

        count = await service.get_user_account_count(
            user_id=user_id,
            active_only=active_only
        )

        return {
            "count": count,
            "user_id": str(user_id)
        }

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to get user account count: {str(e)}")

