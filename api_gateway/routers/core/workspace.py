"""
Workspace Router for API Gateway

Handles workspace management endpoints.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.core import WorkspaceType
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.core.token_service import decode_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/workspaces", tags=["Workspaces"])
security = HTTPBearer()


# ============================================================================
# Request/Response Models
# ============================================================================

class WorkspaceCreateRequest(BaseModel):
    """Create workspace request."""
    name: str = Field(..., min_length=1, max_length=255)
    type: WorkspaceType = Field(default=WorkspaceType.TEAM)
    description: Optional[str] = Field(None, max_length=1000)
    parent_id: Optional[UUID] = None
    slug: Optional[str] = Field(None, min_length=1, max_length=100)
    display_name_override: Optional[str] = Field(None, max_length=100)
    meta_data: Optional[Dict[str, Any]] = None


class WorkspaceUpdateRequest(BaseModel):
    """Update workspace request."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    display_name_override: Optional[str] = Field(None, max_length=100)
    meta_data: Optional[Dict[str, Any]] = None


class WorkspaceMoveRequest(BaseModel):
    """Move workspace request."""
    new_parent_id: Optional[UUID] = None


class WorkspaceCloneRequest(BaseModel):
    """Clone workspace request."""
    new_name: str = Field(..., min_length=1, max_length=255)
    new_slug: Optional[str] = Field(None, min_length=1, max_length=100)
    include_children: bool = Field(default=False)


class WorkspaceResponse(BaseModel):
    """Workspace response."""
    id: UUID
    account_id: UUID
    name: str
    slug: str
    type: WorkspaceType
    description: Optional[str] = None
    parent_id: Optional[UUID] = None
    display_name_override: Optional[str] = None
    created_at: str
    updated_at: str
    deleted_at: Optional[str] = None
    
    @classmethod
    def from_entity(cls, workspace):
        """Create response from workspace entity."""
        return cls(
            id=workspace.id,
            account_id=workspace.account_id,
            name=workspace.name,
            slug=workspace.slug,
            type=workspace.type,
            description=workspace.description,
            parent_id=workspace.parent_id,
            display_name_override=workspace.display_name_override,
            created_at=workspace.created_at.isoformat() if workspace.created_at else "",
            updated_at=workspace.updated_at.isoformat() if workspace.updated_at else "",
            deleted_at=workspace.deleted_at.isoformat() if workspace.deleted_at else None
        )
    
    class Config:
        from_attributes = True


class WorkspaceListResponse(BaseModel):
    """Workspace list response."""
    workspaces: List[WorkspaceResponse]
    total: int
    limit: int
    offset: int


class WorkspaceHierarchyResponse(BaseModel):
    """Workspace hierarchy response."""
    workspace: WorkspaceResponse
    parent: Optional[WorkspaceResponse]
    children: List[WorkspaceResponse]
    path: List[WorkspaceResponse]


class WorkspaceStatsResponse(BaseModel):
    """Workspace statistics response."""
    workspace_id: str
    name: str
    type: str
    child_workspaces: int
    created_at: str
    updated_at: str


# ============================================================================
# Helper Functions
# ============================================================================

async def get_current_user_account(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> UUID:
    """
    Get the current user's account ID from token.
    
    Args:
        credentials: JWT credentials
        
    Returns:
        Account ID
        
    Raises:
        HTTPException: If token is invalid or account not found
    """
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        account_id = payload.get("account_id")
        if not account_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No account associated with user"
            )
        
        return UUID(account_id)
        
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid account ID in token"
        )


# ============================================================================
# Workspace Endpoints
# ============================================================================

@router.post("", response_model=WorkspaceResponse)
@router.post("/", response_model=WorkspaceResponse)
async def create_workspace(
    request: WorkspaceCreateRequest,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Create a new workspace.
    
    Requires authentication and account association.
    """
    try:
        service = WorkspaceService(session)
        
        workspace = await service.create_workspace(
            account_id=account_id,
            name=request.name,
            workspace_type=request.type,
            description=request.description,
            parent_id=request.parent_id,
            slug=request.slug,
            display_name_override=request.display_name_override,
            meta_data=request.meta_data
        )
        
        return WorkspaceResponse.from_entity(workspace)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error creating workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create workspace"
        )


@router.get("", response_model=WorkspaceListResponse)
@router.get("/", response_model=WorkspaceListResponse)
async def list_workspaces(
    workspace_type: Optional[WorkspaceType] = None,
    parent_id: Optional[UUID] = None,
    search: Optional[str] = None,
    include_children: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    List workspaces for the current account.
    
    Supports filtering by type, parent, and search term.
    """
    try:
        service = WorkspaceService(session)
        
        workspaces = await service.list_workspaces(
            account_id=account_id,
            workspace_type=workspace_type,
            parent_id=parent_id,
            include_children=include_children,
            search_term=search,
            limit=limit,
            offset=offset
        )
        
        # Get total count efficiently
        total = await service.count_workspaces(
            account_id=account_id,
            workspace_type=workspace_type,
            parent_id=parent_id,
            search_term=search
        )
        
        return WorkspaceListResponse(
            workspaces=[WorkspaceResponse.from_entity(w) for w in workspaces],
            total=total,
            limit=limit,
            offset=offset
        )
        
    except Exception as e:
        logger.error(f"Error listing workspaces: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list workspaces"
        )


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Get a specific workspace by ID.
    
    Validates that the workspace belongs to the user's account.
    """
    try:
        service = WorkspaceService(session)
        
        workspace = await service.get_workspace(workspace_id=workspace_id)
        
        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        # Verify workspace belongs to user's account
        if workspace.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workspace"
            )
        
        return WorkspaceResponse.from_entity(workspace)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get workspace"
        )


@router.get("/slug/{slug}", response_model=WorkspaceResponse)
async def get_workspace_by_slug(
    slug: str,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Get a workspace by slug.
    
    Slug must be unique within the account.
    """
    try:
        service = WorkspaceService(session)
        
        workspace = await service.get_workspace(
            slug=slug,
            account_id=account_id
        )
        
        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        return WorkspaceResponse.from_entity(workspace)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workspace by slug: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get workspace"
        )


@router.put("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: UUID,
    request: WorkspaceUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Update a workspace.
    
    Only name, description, display_name_override, and meta_data can be updated.
    """
    try:
        service = WorkspaceService(session)
        
        # Verify workspace belongs to user's account
        workspace = await service.get_workspace(workspace_id=workspace_id)
        if not workspace or workspace.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        updated = await service.update_workspace(
            workspace_id=workspace_id,
            name=request.name,
            description=request.description,
            display_name_override=request.display_name_override,
            meta_data=request.meta_data
        )
        
        return WorkspaceResponse.from_entity(updated)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update workspace"
        )


@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: UUID,
    cascade_children: bool = Query(default=False),
    force: bool = Query(default=False),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Delete a workspace.
    
    By default performs soft delete. Use force=true for hard delete.
    Use cascade_children=true to also delete child workspaces.
    """
    try:
        service = WorkspaceService(session)
        
        # Verify workspace belongs to user's account
        workspace = await service.get_workspace(workspace_id=workspace_id)
        if not workspace or workspace.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        deleted = await service.delete_workspace(
            workspace_id=workspace_id,
            cascade_children=cascade_children,
            force=force
        )
        
        if deleted:
            return {"success": True, "message": "Workspace deleted successfully"}
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to delete workspace"
            )
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error deleting workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete workspace"
        )


@router.get("/{workspace_id}/hierarchy", response_model=WorkspaceHierarchyResponse)
async def get_workspace_hierarchy(
    workspace_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Get the full hierarchy of a workspace (parents and children).
    """
    try:
        service = WorkspaceService(session)
        
        # Verify workspace belongs to user's account
        workspace = await service.get_workspace(workspace_id=workspace_id)
        if not workspace or workspace.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        hierarchy = await service.get_workspace_hierarchy(workspace_id)
        
        return WorkspaceHierarchyResponse(
            workspace=WorkspaceResponse.from_entity(hierarchy["workspace"]),
            parent=WorkspaceResponse.from_entity(hierarchy["parent"]) if hierarchy.get("parent") else None,
            children=[WorkspaceResponse.from_entity(c) for c in hierarchy.get("children", [])],
            path=[WorkspaceResponse.from_entity(w) for w in hierarchy.get("path", [])]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workspace hierarchy: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get workspace hierarchy"
        )


@router.post("/{workspace_id}/move", response_model=WorkspaceResponse)
async def move_workspace(
    workspace_id: UUID,
    request: WorkspaceMoveRequest,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Move a workspace to a different parent.
    """
    try:
        service = WorkspaceService(session)
        
        # Verify workspace belongs to user's account
        workspace = await service.get_workspace(workspace_id=workspace_id)
        if not workspace or workspace.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        moved = await service.move_workspace(
            workspace_id=workspace_id,
            new_parent_id=request.new_parent_id
        )
        
        return WorkspaceResponse.from_entity(moved)
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error moving workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to move workspace"
        )


@router.post("/{workspace_id}/clone", response_model=WorkspaceResponse)
async def clone_workspace(
    workspace_id: UUID,
    request: WorkspaceCloneRequest,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Clone a workspace with optional children.
    """
    try:
        service = WorkspaceService(session)
        
        # Verify workspace belongs to user's account
        workspace = await service.get_workspace(workspace_id=workspace_id)
        if not workspace or workspace.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        cloned = await service.clone_workspace(
            source_workspace_id=workspace_id,
            new_name=request.new_name,
            new_slug=request.new_slug,
            include_children=request.include_children
        )
        
        return WorkspaceResponse.from_entity(cloned)
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error cloning workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to clone workspace"
        )


@router.get("/{workspace_id}/stats", response_model=WorkspaceStatsResponse)
async def get_workspace_stats(
    workspace_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_current_user_account)
):
    """
    Get statistics for a workspace.
    """
    try:
        service = WorkspaceService(session)
        
        # Verify workspace belongs to user's account
        workspace = await service.get_workspace(workspace_id=workspace_id)
        if not workspace or workspace.account_id != account_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found"
            )
        
        stats = await service.get_workspace_stats(workspace_id)
        
        return WorkspaceStatsResponse(**stats)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workspace stats: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get workspace statistics"
        )