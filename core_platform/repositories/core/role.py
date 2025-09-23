"""
Role repository for RBAC management.

Manages role definitions and permissions.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, exists, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from ..base_repository import BaseRepository
from core_platform.entities.core.rbac import Role, RolePermission, Permission


class RoleRepository(BaseRepository[Role]):
    """
    Repository for role management.
    
    Features:
    - Role CRUD operations
    - Permission assignment
    - Role hierarchy management
    - Soft delete support
    """
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None
    ):
        """Initialize role repository."""
        super().__init__(Role, session)
        self.current_user_id = current_user_id
        self.request_id = request_id
    
    async def get_by_slug(self, slug: str, account_id: Optional[UUID] = None, workspace_id: Optional[UUID] = None) -> Optional[Role]:
        """
        Get role by slug within an account or workspace.

        Args:
            slug: Role slug identifier
            account_id: Account ID for multi-tenancy (optional for backward compat)
            workspace_id: Workspace ID for workspace-specific roles

        Returns:
            Role if found, None otherwise
        """
        conditions = [self.model.slug == slug]
        if account_id:
            conditions.append(self.model.account_id == account_id)

        # Handle workspace scoping
        if workspace_id:
            conditions.append(self.model.workspace_id == workspace_id)
        else:
            # If no workspace specified, look for account-level roles
            conditions.append(self.model.workspace_id.is_(None))

        stmt = select(self.model).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_name(self, name: str) -> Optional[Role]:
        """
        Get role by name.
        
        Args:
            name: Role display name
            
        Returns:
            Role if found, None otherwise
        """
        stmt = select(self.model).where(
            self.model.name == name
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def find_by_account(self, account_id: UUID, workspace_id: Optional[UUID] = None) -> List[Role]:
        """
        Find all roles for an account or workspace.

        Args:
            account_id: Account ID
            workspace_id: Optional workspace ID for workspace-specific roles

        Returns:
            List of roles for the account/workspace
        """
        if workspace_id:
            # Get both workspace-specific and account-level roles
            stmt = select(self.model).where(
                and_(
                    self.model.account_id == account_id,
                    or_(
                        self.model.workspace_id == workspace_id,
                        self.model.workspace_id.is_(None)
                    )
                )
            ).order_by(self.model.name)
        else:
            # Get only account-level roles
            stmt = select(self.model).where(
                and_(
                    self.model.account_id == account_id,
                    self.model.workspace_id.is_(None)
                )
            ).order_by(self.model.name)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def create_with_permissions(
        self,
        name: str,
        slug: str,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        parent_role_id: Optional[UUID] = None,
        role_level: str = "custom",
        description: Optional[str] = None,
        permission_ids: Optional[List[UUID]] = None,
        **kwargs
    ) -> Role:
        """
        Create a role with initial permissions.

        Args:
            name: Role display name
            slug: Role slug identifier
            account_id: Account ID for multi-tenancy
            workspace_id: Optional workspace ID for workspace-specific roles
            parent_role_id: Optional parent role for hierarchy
            role_level: Role level (admin, manager, user, viewer, custom)
            description: Role description
            permission_ids: List of permission IDs to assign
            **kwargs: Additional role attributes

        Returns:
            Created role with permissions
        """
        # Create the role with workspace and hierarchy support
        role = Role(
            name=name,
            slug=slug,
            description=description,
            account_id=account_id,
            workspace_id=workspace_id,
            parent_role_id=parent_role_id,
            role_level=role_level,
            created_by=self.current_user_id,
            updated_by=self.current_user_id,
            **kwargs
        )
        
        self.session.add(role)
        await self.session.flush()
        
        # Add permissions if provided
        if permission_ids:
            for perm_id in permission_ids:
                role_perm = RolePermission(
                    role_id=role.id,
                    permission_id=perm_id,
                    created_by=self.current_user_id,
                    updated_by=self.current_user_id
                )
                self.session.add(role_perm)
        
        await self.session.flush()
        
        # Load permissions relationship with eager loading of Permission objects
        stmt = select(Role).where(
            Role.id == role.id
        ).options(
            selectinload(Role.role_permissions).selectinload(RolePermission.permission)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()
    
    async def add_permission(
        self,
        role_id: UUID,
        permission_id: UUID
    ) -> bool:
        """
        Add a permission to a role.
        
        Args:
            role_id: Role ID
            permission_id: Permission ID to add
            
        Returns:
            True if added, False if already exists
        """
        # Check if already exists
        stmt = select(exists().where(
            and_(
                RolePermission.role_id == role_id,
                RolePermission.permission_id == permission_id
            )
        ))
        result = await self.session.execute(stmt)
        
        if result.scalar():
            return False
        
        # Create role-permission mapping
        role_perm = RolePermission(
            role_id=role_id,
            permission_id=permission_id,
            created_by=self.current_user_id,
            updated_by=self.current_user_id
        )
        self.session.add(role_perm)
        await self.session.flush()
        
        return True
    
    async def remove_permission(
        self,
        role_id: UUID,
        permission_id: UUID
    ) -> bool:
        """
        Remove a permission from a role.
        
        Args:
            role_id: Role ID
            permission_id: Permission ID to remove
            
        Returns:
            True if removed, False if not found
        """
        stmt = select(RolePermission).where(
            and_(
                RolePermission.role_id == role_id,
                RolePermission.permission_id == permission_id
            )
        )
        result = await self.session.execute(stmt)
        role_perm = result.scalar_one_or_none()
        
        if not role_perm:
            return False
        
        await self.session.delete(role_perm)
        await self.session.flush()
        
        return True
    
    async def get_permissions(self, role_id: UUID) -> List[Permission]:
        """
        Get all permissions for a role.
        
        Args:
            role_id: Role ID
            
        Returns:
            List of permissions
        """
        stmt = select(Permission).join(RolePermission).where(
            RolePermission.role_id == role_id
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def find_by_workspace(
        self,
        workspace_id: UUID
    ) -> List[Role]:
        """
        Find roles specific to a workspace.

        Args:
            workspace_id: Workspace ID

        Returns:
            List of workspace-specific roles
        """
        stmt = select(self.model).where(
            self.model.workspace_id == workspace_id
        ).options(
            selectinload(Role.role_permissions).selectinload(RolePermission.permission),
            selectinload(Role.parent_role)
        ).order_by(self.model.name)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_inherited_roles(
        self,
        role_id: UUID
    ) -> List[Role]:
        """
        Find all child roles that inherit from a parent role.

        Args:
            role_id: Parent role ID

        Returns:
            List of child roles
        """
        stmt = select(self.model).where(
            self.model.parent_role_id == role_id
        ).options(
            selectinload(Role.role_permissions).selectinload(RolePermission.permission)
        ).order_by(self.model.name)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def list_all(self) -> List[Role]:
        """
        List all roles with permissions loaded.
        
        Returns:
            List of all roles
        """
        stmt = select(self.model).options(
            selectinload(Role.role_permissions).selectinload(RolePermission.permission)
        ).order_by(Role.name)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())