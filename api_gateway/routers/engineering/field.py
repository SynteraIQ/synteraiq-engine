"""
Engineering FieldIQ Router - mirrors Finance/CapEx style with workspace-required guards
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.middleware.authorization import PermissionChecker

router = APIRouter(prefix="/engineering/field", tags=["FieldIQ"])


@router.get("")
async def field_overview(
    _: bool = Depends(PermissionChecker("knowledge.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    handler = ServiceHandler(session, current_user)
    if not current_user.workspace_id:
        return handler.error_response(
            message="Workspace context is required for FieldIQ",
            code="WORKSPACE_REQUIRED",
            status_code=400
        )
    return handler.success_response(data={"ok": True}, message="FieldIQ ready")


@router.get("/ask")
async def field_ask(
    q: Optional[str] = Query(None, description="Question to ask FieldIQ"),
    _: bool = Depends(PermissionChecker("knowledge.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    handler = ServiceHandler(session, current_user)
    if not current_user.workspace_id:
        return handler.error_response(
            message="Workspace context is required for FieldIQ",
            code="WORKSPACE_REQUIRED",
            status_code=400
        )
    # For now just echo; later integrate with Knowledge Ask service scoped to field
    return handler.success_response(data={"answer": None, "question": q}, message="Ask endpoint not yet implemented")


@router.get("/upload")
async def field_upload_page(
    _: bool = Depends(PermissionChecker("knowledge.manage")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    handler = ServiceHandler(session, current_user)
    if not current_user.workspace_id:
        return handler.error_response(
            message="Workspace context is required for FieldIQ",
            code="WORKSPACE_REQUIRED",
            status_code=400
        )
    return handler.success_response(data={"ok": True}, message="Upload endpoint not yet implemented")


