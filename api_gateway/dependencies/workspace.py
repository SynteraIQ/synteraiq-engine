"""
Workspace dependencies for API Gateway
"""

from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.core.workspace import Workspace
from .auth import get_current_user, CurrentUser


async def get_current_workspace_optional(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Optional[Workspace]:
    """
    Get current workspace from user context (optional).

    Returns None if no workspace is specified, allowing for account-level operations.

    Args:
        current_user: Current user from JWT token
        session: Database session

    Returns:
        Workspace entity or None if no workspace context
    """
    if not current_user.workspace_id:
        return None

    # Query workspace from database
    stmt = select(Workspace).where(Workspace.id == current_user.workspace_id)
    result = await session.execute(stmt)
    workspace = result.scalar_one_or_none()

    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workspace {current_user.workspace_id} not found"
        )

    return workspace


async def get_current_workspace(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Workspace:
    """
    Get current workspace from user context (required).

    Args:
        current_user: Current user from JWT token
        session: Database session

    Returns:
        Workspace entity for the current user's workspace

    Raises:
        HTTPException: If no workspace is found or user has no workspace access
    """
    if not current_user.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace is required for this operation. Please provide X-Workspace-Id header."
        )

    # Query workspace from database
    stmt = select(Workspace).where(Workspace.id == current_user.workspace_id)
    result = await session.execute(stmt)
    workspace = result.scalar_one_or_none()

    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )

    return workspace
