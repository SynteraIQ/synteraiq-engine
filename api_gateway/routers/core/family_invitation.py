from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.family_invitation import FamilyInvitationCreate
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.services.core.family_invitation_service import (
    FamilyInvitationError,
    FamilyInvitationService,
)

router = APIRouter(prefix="/family-safety/invitations", tags=["Family Safety"])


@router.get("")
async def list_family_invitations(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        invitations = await FamilyInvitationService(session).list(current_user.account_id, current_user.id)
        return {"success": True, "data": invitations}
    except FamilyInvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("")
async def create_family_invitation(
    request: FamilyInvitationCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        invitation = await FamilyInvitationService(session).create(
            current_user.account_id,
            current_user.id,
            request.email,
            request.member_name,
            request.relationship,
        )
        return {"success": True, "data": invitation}
    except FamilyInvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.delete("/{invitation_id}")
async def revoke_family_invitation(
    invitation_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        await FamilyInvitationService(session).revoke(current_user.account_id, current_user.id, invitation_id)
        return {"success": True, "message": "Invitation revoked."}
    except FamilyInvitationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
