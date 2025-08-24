"""
Workspace Router for API Gateway - Simplified
"""

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from api_gateway.dependencies.auth import get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.workspace import Workspace
from core_platform.exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/workspaces", tags=["Workspaces"])

# ============================================================================
# Request/Response Models
# ============================================================================

class WorkspaceCreate(BaseModel):
    name: str
    slug: str
    description: Optional[str] = None
    metadata: Optional[dict] = None

class WorkspaceResponse(BaseModel):
    id: UUID
    account_id: UUID
    name: str
    slug: str
    description: Optional[str]
    is_active: bool
    created_at: str
    updated_at: str

# ============================================================================
# Endpoints
# ============================================================================

@router.get("/", response_model=List[WorkspaceResponse])
async def list_workspaces(
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """List all workspaces for the current account."""
    try:
        account_id = UUID(current_user["account_id"])
        
        # Query workspaces directly
        stmt = select(Workspace).where(
            Workspace.account_id == account_id,
            Workspace.deleted_at.is_(None)
        )
        result = await session.execute(stmt)
        workspaces = result.scalars().all()
        
        return [
            WorkspaceResponse(
                id=ws.id,
                account_id=ws.account_id,
                name=ws.name,
                slug=ws.slug,
                description=ws.description,
                is_active=ws.is_active,
                created_at=ws.created_at.isoformat(),
                updated_at=ws.updated_at.isoformat()
            )
            for ws in workspaces
        ]
    except Exception as e:
        logger.error(f"Error listing workspaces: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Get a specific workspace by ID."""
    try:
        # Query workspace directly
        stmt = select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.deleted_at.is_(None)
        )
        result = await session.execute(stmt)
        workspace = result.scalar_one_or_none()
        
        if not workspace:
            raise HTTPException(
                status_code=404,
                detail=f"Workspace {workspace_id} not found"
            )
        
        # Check if user has access to this workspace
        if str(workspace.account_id) != current_user["account_id"]:
            raise HTTPException(
                status_code=403,
                detail="Access denied to this workspace"
            )
        
        return WorkspaceResponse(
            id=workspace.id,
            account_id=workspace.account_id,
            name=workspace.name,
            slug=workspace.slug,
            description=workspace.description,
            is_active=workspace.is_active,
            created_at=workspace.created_at.isoformat(),
            updated_at=workspace.updated_at.isoformat()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workspace: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/", response_model=WorkspaceResponse, status_code=201)
async def create_workspace(
    workspace_data: WorkspaceCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Create a new workspace."""
    try:
        # Create workspace directly
        workspace = Workspace(
            account_id=UUID(current_user["account_id"]),
            name=workspace_data.name,
            slug=workspace_data.slug,
            description=workspace_data.description,
            metadata=workspace_data.metadata or {},
            is_active=True,
            created_by=UUID(current_user["user_id"]),
            updated_by=UUID(current_user["user_id"])
        )
        
        session.add(workspace)
        await session.commit()
        await session.refresh(workspace)
        
        return WorkspaceResponse(
            id=workspace.id,
            account_id=workspace.account_id,
            name=workspace.name,
            slug=workspace.slug,
            description=workspace.description,
            is_active=workspace.is_active,
            created_at=workspace.created_at.isoformat(),
            updated_at=workspace.updated_at.isoformat()
        )
    except Exception as e:
        await session.rollback()
        logger.error(f"Error creating workspace: {e}")
        if "duplicate key" in str(e).lower():
            raise HTTPException(status_code=409, detail="Workspace with this slug already exists")
        raise HTTPException(status_code=500, detail=str(e))