"""
Workspace Repository - Data access layer for workspace entities
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.core import Workspace, WorkspaceType, Account


class WorkspaceRepository:
    """Repository for workspace data operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_by_id(self, workspace_id: UUID) -> Optional[Workspace]:
        """
        Get workspace by ID.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Workspace if found, None otherwise
        """
        stmt = select(Workspace).where(
            and_(
                Workspace.id == workspace_id,
                Workspace.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_slug(self, slug: str, account_id: UUID) -> Optional[Workspace]:
        """
        Get workspace by slug within an account.
        
        Args:
            slug: Workspace slug
            account_id: Account ID
            
        Returns:
            Workspace if found, None otherwise
        """
        stmt = select(Workspace).where(
            and_(
                Workspace.slug == slug,
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_account(
        self,
        account_id: UUID,
        workspace_type: Optional[WorkspaceType] = None,
        include_children: bool = False
    ) -> List[Workspace]:
        """
        Get all workspaces for an account.
        
        Args:
            account_id: Account ID
            workspace_type: Optional filter by workspace type
            include_children: Whether to include child workspaces
            
        Returns:
            List of workspaces
        """
        stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )
        
        if workspace_type:
            stmt = stmt.where(Workspace.type == workspace_type)
        
        if include_children:
            stmt = stmt.options(selectinload(Workspace.children))
        
        stmt = stmt.options(selectinload(Workspace.account))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_hierarchy(self, workspace_id: UUID) -> Dict[str, Any]:
        """
        Get the full hierarchy of a workspace (parents and children).
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Dictionary with workspace hierarchy
        """
        # Get workspace with parent and children
        stmt = select(Workspace).where(
            and_(
                Workspace.id == workspace_id,
                Workspace.deleted_at.is_(None)
            )
        ).options(
            selectinload(Workspace.parent),
            selectinload(Workspace.children),
            selectinload(Workspace.account)
        )
        
        result = await self.session.execute(stmt)
        workspace = result.scalar_one_or_none()
        
        if not workspace:
            return {}
        
        # Build hierarchy
        hierarchy = {
            "workspace": workspace,
            "parent": workspace.parent,
            "children": workspace.children,
            "path": await self._get_workspace_path(workspace)
        }
        
        return hierarchy
    
    async def _get_workspace_path(self, workspace: Workspace) -> List[Workspace]:
        """
        Get the full path from root to this workspace.
        
        Args:
            workspace: Current workspace
            
        Returns:
            List of workspaces from root to current
        """
        path = []
        current = workspace
        
        while current:
            path.insert(0, current)
            if current.parent_id:
                stmt = select(Workspace).where(Workspace.id == current.parent_id)
                result = await self.session.execute(stmt)
                current = result.scalar_one_or_none()
            else:
                current = None
        
        return path
    
    async def create_workspace(
        self,
        account_id: UUID,
        name: str,
        slug: str,
        workspace_type: WorkspaceType = WorkspaceType.TEAM,
        description: Optional[str] = None,
        parent_id: Optional[UUID] = None,
        display_name_override: Optional[str] = None,
        meta_data: Optional[Dict[str, Any]] = None
    ) -> Workspace:
        """
        Create a new workspace.
        
        Args:
            account_id: Account ID
            name: Workspace name
            slug: Workspace slug (must be unique within account)
            workspace_type: Type of workspace
            description: Optional description
            parent_id: Optional parent workspace ID
            display_name_override: Optional display name override
            meta_data: Optional metadata
            
        Returns:
            Created workspace
        """
        # Check if slug already exists in account
        existing = await self.get_by_slug(slug, account_id)
        if existing:
            raise ValueError(f"Workspace with slug '{slug}' already exists in this account")
        
        # Validate parent workspace if provided
        if parent_id:
            parent = await self.get_by_id(parent_id)
            if not parent or parent.account_id != account_id:
                raise ValueError("Invalid parent workspace")
        
        workspace = Workspace(
            account_id=account_id,
            name=name,
            slug=slug,
            type=workspace_type,
            description=description,
            parent_id=parent_id,
            display_name_override=display_name_override
        )
        
        self.session.add(workspace)
        await self.session.commit()
        await self.session.refresh(workspace)
        
        return workspace
    
    async def update_workspace(
        self,
        workspace_id: UUID,
        name: Optional[str] = None,
        description: Optional[str] = None,
        display_name_override: Optional[str] = None,
        meta_data: Optional[Dict[str, Any]] = None
    ) -> Optional[Workspace]:
        """
        Update a workspace.
        
        Args:
            workspace_id: Workspace ID
            name: Optional new name
            description: Optional new description
            display_name_override: Optional new display name
            meta_data: Optional new metadata
            
        Returns:
            Updated workspace if found
        """
        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return None
        
        if name is not None:
            workspace.name = name
        if description is not None:
            workspace.description = description
        if display_name_override is not None:
            workspace.display_name_override = display_name_override
        if meta_data is not None:
            workspace.meta_data = meta_data
        
        workspace.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(workspace)
        
        return workspace
    
    async def soft_delete_workspace(
        self,
        workspace_id: UUID,
        cascade_children: bool = False
    ) -> bool:
        """
        Soft delete a workspace.
        
        Args:
            workspace_id: Workspace ID
            cascade_children: Whether to also delete child workspaces
            
        Returns:
            True if deleted, False if not found
        """
        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return False
        
        # Delete children if requested
        if cascade_children and workspace.children:
            for child in workspace.children:
                await self.soft_delete_workspace(child.id, cascade_children=True)
        
        workspace.deleted_at = datetime.now(timezone.utc)
        await self.session.commit()
        
        return True
    
    async def delete(self, workspace_id: UUID) -> bool:
        """
        Hard delete a workspace from the database.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            True if deleted, False if not found
        """
        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return False
        
        await self.session.delete(workspace)
        await self.session.commit()
        
        return True
    
    async def get_workspace_stats(self, workspace_id: UUID) -> Dict[str, Any]:
        """
        Get statistics for a workspace.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Dictionary with workspace statistics
        """
        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return {}
        
        # Count child workspaces
        child_count_stmt = select(func.count(Workspace.id)).where(
            and_(
                Workspace.parent_id == workspace_id,
                Workspace.deleted_at.is_(None)
            )
        )
        child_count_result = await self.session.execute(child_count_stmt)
        child_count = child_count_result.scalar() or 0
        
        # TODO: Add more statistics (users, projects, etc.)
        
        return {
            "workspace_id": str(workspace_id),
            "name": workspace.name,
            "type": workspace.type.value,
            "child_workspaces": child_count,
            "created_at": workspace.created_at,
            "updated_at": workspace.updated_at
        }
    
    async def count_workspaces(
        self,
        account_id: UUID,
        search_term: Optional[str] = None,
        workspace_type: Optional[WorkspaceType] = None,
        parent_id: Optional[UUID] = None
    ) -> int:
        """
        Count workspaces with filters.
        
        Args:
            account_id: Account ID
            search_term: Optional search term for name/slug
            workspace_type: Optional workspace type filter
            parent_id: Optional parent workspace filter
            
        Returns:
            Count of matching workspaces
        """
        stmt = select(func.count(Workspace.id)).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )
        
        if search_term:
            search_pattern = f"%{search_term}%"
            stmt = stmt.where(
                or_(
                    Workspace.name.ilike(search_pattern),
                    Workspace.slug.ilike(search_pattern),
                    Workspace.description.ilike(search_pattern)
                )
            )
        
        if workspace_type:
            stmt = stmt.where(Workspace.type == workspace_type)
        
        if parent_id is not None:
            stmt = stmt.where(Workspace.parent_id == parent_id)
        
        result = await self.session.execute(stmt)
        return result.scalar() or 0
    
    async def search_workspaces(
        self,
        account_id: UUID,
        search_term: Optional[str] = None,
        workspace_type: Optional[WorkspaceType] = None,
        parent_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Workspace]:
        """
        Search workspaces with filters.
        
        Args:
            account_id: Account ID
            search_term: Optional search term for name/slug
            workspace_type: Optional workspace type filter
            parent_id: Optional parent workspace filter
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of matching workspaces
        """
        stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )
        
        if search_term:
            search_pattern = f"%{search_term}%"
            stmt = stmt.where(
                or_(
                    Workspace.name.ilike(search_pattern),
                    Workspace.slug.ilike(search_pattern),
                    Workspace.description.ilike(search_pattern)
                )
            )
        
        if workspace_type:
            stmt = stmt.where(Workspace.type == workspace_type)
        
        if parent_id is not None:
            stmt = stmt.where(Workspace.parent_id == parent_id)
        
        stmt = stmt.limit(limit).offset(offset)
        stmt = stmt.order_by(Workspace.name)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())