from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.family_safety_setup import FamilySafetySetup
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.services.core.family_safety_setup_service import (
    FamilySafetySetupError,
    FamilySafetySetupService,
)

router = APIRouter(prefix="/family-safety/setup", tags=["Family Safety"])


@router.get("")
async def get_family_safety_setup(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        setup = await FamilySafetySetupService(session).get_setup(
            account_id=current_user.account_id,
            user_id=current_user.id,
        )
        return {"success": True, "data": setup}
    except FamilySafetySetupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.put("")
async def save_family_safety_setup(
    request: FamilySafetySetup,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        setup = await FamilySafetySetupService(session).save_setup(
            account_id=current_user.account_id,
            user_id=current_user.id,
            setup_data=request.model_dump(mode="json"),
        )
        return {"success": True, "data": setup, "message": "Household setup saved."}
    except FamilySafetySetupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
