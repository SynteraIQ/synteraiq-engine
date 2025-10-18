"""
Workspace Repository - Data access layer for workspace entities
"""

from typing import Any, Dict, List, Optional, Tuple, Type
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.account import Account
from core_platform.repositories.base_repository import BaseRepository

class WorkspaceRepository(BaseRepository[Workspace]):
    """Repository for workspace data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(Workspace, session)
    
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
                Workspace.id == workspace_id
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
                Workspace.account_id == account_id
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def exists_by_slug(self, account_id: UUID, slug: str) -> bool:
        """
        Check if a workspace with the given slug exists in the account.
        
        Args:
            account_id: Account ID
            slug: Workspace slug to check
            
        Returns:
            True if workspace exists, False otherwise
        """
        workspace = await self.get_by_slug(slug, account_id)
        return workspace is not None
    
    async def get_by_account(
        self,
        account_id: UUID,
        workspace_type: Optional[str] = None,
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
                Workspace.account_id == account_id
            )
        )
        
        if workspace_type:
            stmt = stmt.where(Workspace.type == workspace_type)
        
        if include_children:
            stmt = stmt.options(selectinload(Workspace.children))
        
        stmt = stmt.options(selectinload(Workspace.account))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_default_workspace(self, account_id: UUID) -> Optional[Workspace]:
        """
        Get the default workspace for an account.

        Tries to find a workspace marked as default first, then falls back to any workspace.

        Args:
            account_id: Account ID

        Returns:
            Default workspace or None
        """
        # Try to find a workspace marked as default
        stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.is_default == True
            )
        ).limit(1)
        result = await self.session.execute(stmt)
        workspace = result.scalar_one_or_none()

        if workspace:
            return workspace

        # Fallback to any workspace for the account
        stmt = select(Workspace).where(
            Workspace.account_id == account_id
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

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
                Workspace.id == workspace_id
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
        workspace_type: str = 'TEAM',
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
            workspace_type: Type[Any]of workspace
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
        
        return await super().create(workspace)
    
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
        
        # Use base soft delete
        return await super().soft_delete(workspace_id)
    
    async def delete(self, workspace_id: UUID) -> bool:
        """
        Hard delete a workspace from the database.
        
        Args:
            workspace_id: Workspace ID
            
        Returns:
            True if deleted, False if not found
        """
        # Use base delete for hard delete
        return await super().delete(workspace_id)
    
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
                Workspace.parent_id == workspace_id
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
        workspace_type: Optional[str] = None,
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
                Workspace.account_id == account_id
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
        workspace_type: Optional[str] = None,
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
                Workspace.account_id == account_id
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

    async def find_by_account_with_pagination(
        self,
        account_id: UUID,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        status: Optional[str] = None,
        workspace_type: Optional[str] = None,
        parent_id: Optional[UUID] = None
    ) -> Tuple[List[Workspace], int, int]:
        """
        Get workspaces by account with pagination.
        Only uses fields that exist in the Workspace entity: account_id, name, slug, description, is_default
        
        Args:
            account_id: Account ID
            page: Page number (1-based)
            page_size: Items per page
            search: Search by name, slug, or description
            status: Filter by status (ignored - no status field)
            workspace_type: Filter by workspace type (ignored - no type field)
            parent_id: Filter by parent workspace (ignored - no parent_id field)
            
        Returns:
            Tuple of (items, total_count, total_pages)
        """
        
        # Build base query with account isolation (CRITICAL for tenant isolation)
        base_stmt = select(Workspace).where(
            Workspace.account_id == account_id,  # REQUIRED - Tenant isolation
            Workspace.deleted_at.is_(None)  # Only active workspaces (soft delete check)
        )
        
        # Add search filter if provided
        if search:
            search_pattern = f"%{search}%"
            base_stmt = base_stmt.where(
                or_(
                    Workspace.name.ilike(search_pattern),
                    Workspace.slug.ilike(search_pattern),
                    Workspace.description.ilike(search_pattern)
                )
            )
        
        # Get total count
        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0
        
        # Calculate pagination
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        offset = (page - 1) * page_size
        
        # Apply pagination and ordering
        items_stmt = base_stmt.order_by(
            Workspace.name
        ).limit(page_size).offset(offset)
        
        # Load account relationship
        items_stmt = items_stmt.options(
            selectinload(Workspace.account)
        )
        
        # Execute query
        items_result = await self.session.execute(items_stmt)
        items = list(items_result.scalars().all())
        
        return items, total, total_pages
    
    async def count_by_account(self, account_id: UUID) -> int:
        """
        Count workspaces in an account.
        
        Args:
            account_id: Account ID
            
        Returns:
            Number of workspaces in the account
        """
        stmt = select(func.count(Workspace.id)).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar() or 0

    # =========================================================================
    # Hierarchy Methods
    # =========================================================================

    async def get_children(
        self,
        parent_id: UUID,
        account_id: UUID,
        type_filter: Optional[str] = None
    ) -> List[Workspace]:
        """
        Get direct children of a workspace.

        Args:
            parent_id: Parent workspace ID
            account_id: Account ID for security
            type_filter: Filter by workspace type

        Returns:
            List of child workspaces
        """
        conditions = [
            Workspace.parent_id == parent_id,
            Workspace.account_id == account_id,
            Workspace.deleted_at.is_(None)
        ]

        if type_filter:
            conditions.append(Workspace.type == type_filter)

        stmt = select(Workspace).where(and_(*conditions)).order_by(Workspace.name)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_descendants(
        self,
        parent_id: UUID,
        account_id: UUID,
        type_filter: Optional[str] = None,
        max_depth: Optional[int] = None
    ) -> List[Workspace]:
        """
        Get all descendants of a workspace recursively.

        Args:
            parent_id: Parent workspace ID
            account_id: Account ID for security
            type_filter: Filter by workspace type
            max_depth: Maximum depth to traverse

        Returns:
            List of descendant workspaces
        """
        descendants = []
        visited = set()

        async def collect_descendants(current_parent_id: UUID, current_depth: int = 0):
            if current_parent_id in visited:
                return  # Prevent infinite loops
            visited.add(current_parent_id)

            if max_depth is not None and current_depth >= max_depth:
                return

            # Get direct children
            children = await self.get_children(
                parent_id=current_parent_id,
                account_id=account_id,
                type_filter=type_filter
            )

            for child in children:
                descendants.append(child)
                # Recursively get grandchildren
                await collect_descendants(child.id, current_depth + 1)

        await collect_descendants(parent_id)
        return descendants

    async def get_roots(
        self,
        account_id: UUID,
        type_filter: Optional[str] = None
    ) -> List[Workspace]:
        """
        Get all root workspaces (no parent) for an account.

        Args:
            account_id: Account ID
            type_filter: Filter by workspace type

        Returns:
            List of root workspaces
        """
        conditions = [
            Workspace.parent_id.is_(None),
            Workspace.account_id == account_id,
            Workspace.deleted_at.is_(None)
        ]

        if type_filter:
            conditions.append(Workspace.type == type_filter)

        stmt = select(Workspace).where(and_(*conditions)).order_by(Workspace.name)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_children(self, parent_id: UUID) -> int:
        """
        Count direct children of a workspace.

        Args:
            parent_id: Parent workspace ID

        Returns:
            Number of direct children
        """
        stmt = select(func.count(Workspace.id)).where(
            and_(
                Workspace.parent_id == parent_id,
                Workspace.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

