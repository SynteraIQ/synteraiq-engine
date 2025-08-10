"""
Workspace Service - Business logic layer for workspace operations
"""

import re
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core import Workspace, WorkspaceType, Account
from core_platform.data_layer.core_repository import WorkspaceRepository, AccountRepository


class WorkspaceService:
    """Service layer for workspace operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.workspace_repo = WorkspaceRepository(session)
        self.account_repo = AccountRepository(session)
    
    @staticmethod
    def generate_slug(name: str) -> str:
        """
        Generate a URL-friendly slug from workspace name.
        
        Args:
            name: Workspace name
            
        Returns:
            Generated slug
        """
        # Convert to lowercase
        slug = name.lower()
        # Replace spaces and special characters with hyphens
        slug = re.sub(r'[^a-z0-9]+', '-', slug)
        # Remove leading/trailing hyphens
        slug = slug.strip('-')
        # Limit length
        slug = slug[:100]
        return slug
    
    async def create_workspace(
        self,
        account_id: UUID,
        name: str,
        workspace_type: WorkspaceType = WorkspaceType.TEAM,
        description: Optional[str] = None,
        parent_id: Optional[UUID] = None,
        slug: Optional[str] = None,
        display_name_override: Optional[str] = None,
        meta_data: Optional[Dict[str, Any]] = None
    ) -> Workspace:
        """
        Create a new workspace with validation.
        
        Args:
            account_id: Account ID
            name: Workspace name
            workspace_type: Type of workspace
            description: Optional description
            parent_id: Optional parent workspace ID
            slug: Optional custom slug
            display_name_override: Optional display name
            meta_data: Optional metadata
            
        Returns:
            Created workspace
            
        Raises:
            ValueError: If validation fails
        """
        # Validate account exists
        account = await self.account_repo.get_by_id(account_id)
        if not account:
            raise ValueError(f"Account {account_id} not found")
        
        # Generate slug if not provided
        if not slug:
            slug = self.generate_slug(name)
            # Make unique if needed
            base_slug = slug
            counter = 1
            while await self.workspace_repo.get_by_slug(slug, account_id):
                slug = f"{base_slug}-{counter}"
                counter += 1
        else:
            # Validate custom slug
            if not re.match(r'^[a-z0-9-]+$', slug):
                raise ValueError("Slug must contain only lowercase letters, numbers, and hyphens")
        
        # Validate parent workspace if provided
        if parent_id:
            parent = await self.workspace_repo.get_by_id(parent_id)
            if not parent:
                raise ValueError(f"Parent workspace {parent_id} not found")
            if parent.account_id != account_id:
                raise ValueError("Parent workspace must belong to the same account")
            
            # Validate workspace type hierarchy
            if workspace_type == WorkspaceType.ORGANIZATION and parent.type != WorkspaceType.ORGANIZATION:
                raise ValueError("Organization can only be child of another organization")
        
        # Create workspace
        workspace = await self.workspace_repo.create_workspace(
            account_id=account_id,
            name=name,
            slug=slug,
            workspace_type=workspace_type,
            description=description,
            parent_id=parent_id,
            display_name_override=display_name_override,
            meta_data=meta_data
        )
        
        return workspace
    
    async def get_workspace(
        self,
        workspace_id: Optional[UUID] = None,
        slug: Optional[str] = None,
        account_id: Optional[UUID] = None
    ) -> Optional[Workspace]:
        """
        Get a workspace by ID or slug.
        
        Args:
            workspace_id: Optional workspace ID
            slug: Optional workspace slug
            account_id: Required if using slug
            
        Returns:
            Workspace if found
            
        Raises:
            ValueError: If parameters are invalid
        """
        if workspace_id:
            return await self.workspace_repo.get_by_id(workspace_id)
        elif slug and account_id:
            return await self.workspace_repo.get_by_slug(slug, account_id)
        else:
            raise ValueError("Either workspace_id or (slug and account_id) must be provided")
    
    async def count_workspaces(
        self,
        account_id: UUID,
        workspace_type: Optional[WorkspaceType] = None,
        parent_id: Optional[UUID] = None,
        search_term: Optional[str] = None
    ) -> int:
        """
        Count workspaces with filters.
        
        Args:
            account_id: Account ID
            workspace_type: Optional workspace type filter
            parent_id: Optional parent workspace filter
            search_term: Optional search term
            
        Returns:
            Count of workspaces
        """
        return await self.workspace_repo.count_workspaces(
            account_id=account_id,
            search_term=search_term,
            workspace_type=workspace_type,
            parent_id=parent_id
        )
    
    async def list_workspaces(
        self,
        account_id: UUID,
        workspace_type: Optional[WorkspaceType] = None,
        parent_id: Optional[UUID] = None,
        include_children: bool = False,
        search_term: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Workspace]:
        """
        List workspaces with filters.
        
        Args:
            account_id: Account ID
            workspace_type: Optional workspace type filter
            parent_id: Optional parent workspace filter
            include_children: Whether to include child workspaces
            search_term: Optional search term
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of workspaces
        """
        if search_term:
            return await self.workspace_repo.search_workspaces(
                account_id=account_id,
                search_term=search_term,
                workspace_type=workspace_type,
                parent_id=parent_id,
                limit=limit,
                offset=offset
            )
        else:
            workspaces = await self.workspace_repo.get_by_account(
                account_id=account_id,
                workspace_type=workspace_type,
                include_children=include_children
            )
            
            # Filter by parent if specified
            if parent_id is not None:
                workspaces = [w for w in workspaces if w.parent_id == parent_id]
            
            # Apply pagination
            return workspaces[offset:offset + limit]
    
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
        # Validate workspace exists
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if not workspace:
            return None
        
        # Update workspace
        return await self.workspace_repo.update_workspace(
            workspace_id=workspace_id,
            name=name,
            description=description,
            display_name_override=display_name_override,
            meta_data=meta_data
        )
    
    async def delete_workspace(
        self,
        workspace_id: UUID,
        cascade_children: bool = False,
        force: bool = False
    ) -> bool:
        """
        Delete a workspace.
        
        Args:
            workspace_id: Workspace ID
            cascade_children: Whether to delete child workspaces
            force: Whether to force delete (hard delete)
            
        Returns:
            True if deleted
        """
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if not workspace:
            return False
        
        # Check for child workspaces if not cascading
        if not cascade_children:
            children = await self.workspace_repo.get_by_account(
                account_id=workspace.account_id
            )
            has_children = any(w.parent_id == workspace_id for w in children)
            if has_children:
                raise ValueError("Cannot delete workspace with child workspaces")
        
        if force:
            # Hard delete (not implemented in repository yet)
            return await self.workspace_repo.delete(workspace_id)
        else:
            # Soft delete
            return await self.workspace_repo.soft_delete_workspace(
                workspace_id=workspace_id,
                cascade_children=cascade_children
            )
    
    async def get_workspace_hierarchy(self, workspace_id: UUID) -> Dict[str, Any]:
        """
        Get the full hierarchy of a workspace.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Workspace hierarchy information
        """
        return await self.workspace_repo.get_hierarchy(workspace_id)
    
    async def move_workspace(
        self,
        workspace_id: UUID,
        new_parent_id: Optional[UUID] = None
    ) -> Optional[Workspace]:
        """
        Move a workspace to a different parent.
        
        Args:
            workspace_id: Workspace ID to move
            new_parent_id: New parent workspace ID (None for root)
            
        Returns:
            Updated workspace if successful
            
        Raises:
            ValueError: If move is invalid
        """
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if not workspace:
            return None
        
        # Validate new parent
        if new_parent_id:
            new_parent = await self.workspace_repo.get_by_id(new_parent_id)
            if not new_parent:
                raise ValueError("New parent workspace not found")
            if new_parent.account_id != workspace.account_id:
                raise ValueError("Cannot move workspace to different account")
            
            # Check for circular reference
            if new_parent_id == workspace_id:
                raise ValueError("Workspace cannot be its own parent")
            
            # Check if new parent is a descendant of this workspace
            hierarchy = await self.get_workspace_hierarchy(new_parent_id)
            path = hierarchy.get("path", [])
            if any(w.id == workspace_id for w in path):
                raise ValueError("Cannot move workspace to its own descendant")
        
        # Update parent
        workspace.parent_id = new_parent_id
        workspace.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(workspace)
        
        return workspace
    
    async def get_workspace_stats(self, workspace_id: UUID) -> Dict[str, Any]:
        """
        Get statistics for a workspace.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            Workspace statistics
        """
        return await self.workspace_repo.get_workspace_stats(workspace_id)
    
    async def clone_workspace(
        self,
        source_workspace_id: UUID,
        new_name: str,
        new_slug: Optional[str] = None,
        include_children: bool = False
    ) -> Workspace:
        """
        Clone a workspace with optional children.
        
        Args:
            source_workspace_id: Source workspace ID
            new_name: Name for cloned workspace
            new_slug: Optional slug for cloned workspace
            include_children: Whether to clone child workspaces
            
        Returns:
            Cloned workspace
        """
        source = await self.workspace_repo.get_by_id(source_workspace_id)
        if not source:
            raise ValueError("Source workspace not found")
        
        # Create clone
        cloned = await self.create_workspace(
            account_id=source.account_id,
            name=new_name,
            workspace_type=source.type,
            description=f"Cloned from {source.name}",
            parent_id=source.parent_id,
            slug=new_slug,
            display_name_override=source.display_name_override,
            meta_data={
                **source.meta_data,
                "cloned_from": str(source_workspace_id),
                "cloned_at": datetime.now(timezone.utc).isoformat()
            }
        )
        
        # Clone children if requested
        if include_children:
            children = await self.workspace_repo.get_by_account(
                account_id=source.account_id
            )
            source_children = [w for w in children if w.parent_id == source_workspace_id]
            
            for child in source_children:
                # Clone child workspace with new parent pointing to the cloned parent
                await self._clone_workspace_with_parent(
                    source_workspace_id=child.id,
                    new_name=f"{child.name} (Copy)",
                    new_parent_id=cloned.id,
                    include_children=True
                )
        
        return cloned
    
    async def _clone_workspace_with_parent(
        self,
        source_workspace_id: UUID,
        new_name: str,
        new_parent_id: UUID,
        new_slug: Optional[str] = None,
        include_children: bool = False
    ) -> Workspace:
        """
        Internal helper to clone a workspace with a specific parent.
        Used for recursive cloning of children.
        
        Args:
            source_workspace_id: Source workspace ID
            new_name: Name for cloned workspace
            new_parent_id: Parent ID for the cloned workspace
            new_slug: Optional slug for cloned workspace
            include_children: Whether to clone child workspaces
            
        Returns:
            Cloned workspace
        """
        source = await self.workspace_repo.get_by_id(source_workspace_id)
        if not source:
            raise ValueError("Source workspace not found")
        
        # Create clone with specified parent
        cloned = await self.create_workspace(
            account_id=source.account_id,
            name=new_name,
            workspace_type=source.type,
            description=f"Cloned from {source.name}",
            parent_id=new_parent_id,  # Use the specified parent
            slug=new_slug,
            display_name_override=source.display_name_override,
            meta_data={
                **source.meta_data,
                "cloned_from": str(source_workspace_id),
                "cloned_at": datetime.now(timezone.utc).isoformat()
            }
        )
        
        # Clone children if requested
        if include_children:
            children = await self.workspace_repo.get_by_account(
                account_id=source.account_id
            )
            source_children = [w for w in children if w.parent_id == source_workspace_id]
            
            for child in source_children:
                # Recursively clone child with the cloned workspace as parent
                await self._clone_workspace_with_parent(
                    source_workspace_id=child.id,
                    new_name=f"{child.name} (Copy)",
                    new_parent_id=cloned.id,
                    include_children=True
                )
        
        return cloned