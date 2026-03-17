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
from core_platform.utils.search import build_tokenized_search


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

    async def get_by_slug(
        self, slug: str, account_id: Optional[UUID] = None, include_deleted: bool = False
    ) -> Optional[Role]:
        """
        Get role by slug within an account.

        Args:
            slug: Role slug identifier
            account_id: Account ID for multi-tenancy
            include_deleted: If True, include soft-deleted roles

        Returns:
            Role if found, None otherwise
        """
        conditions = [self.model.slug == slug]
        if account_id:
            conditions.append(self.model.account_id == account_id)

        stmt = select(self.model).where(and_(*conditions))
        if not include_deleted:
            stmt = self._apply_soft_delete_filter(stmt)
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

    async def get_by_id_with_permissions(self, role_id: UUID) -> Optional[Role]:
        """
        Get role by ID with permissions eagerly loaded.

        Args:
            role_id: Role ID

        Returns:
            Role with permissions loaded, or None
        """
        stmt = select(self.model).where(
            self.model.id == role_id
        ).options(
            selectinload(self.model.role_permissions).selectinload(RolePermission.permission)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_account(
        self,
        account_id: UUID,
        load_permissions: bool = False
    ) -> List[Role]:
        """
        Find all roles for an account.

        Args:
            account_id: Account ID
            load_permissions: If True, eagerly load role permissions

        Returns:
            List of roles for the account
        """
        stmt = select(self.model).where(
            self.model.account_id == account_id
        ).order_by(self.model.name)

        # Optionally eager load permissions
        if load_permissions:
            stmt = stmt.options(
                selectinload(self.model.role_permissions).selectinload(RolePermission.permission)
            )

        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all() if load_permissions else result.scalars().all())

    async def find_by_account_with_pagination(
        self,
        account_id: UUID,
        page: int = 1,
        page_size: int = 20,
        include_system: bool = True,
        search: Optional[str] = None,
        load_permissions: bool = True
    ) -> tuple:
        """
        Find roles for an account with database-level pagination.

        Args:
            account_id: Account ID
            page: Page number (1-based)
            page_size: Items per page
            include_system: Include system roles
            search: Optional search term for name or description
            load_permissions: If True, eagerly load role permissions

        Returns:
            Tuple of (roles, total_count, total_pages)
        """
        conditions = [self.model.account_id == account_id]

        if not include_system:
            conditions.append(self.model.is_system == False)

        if search:
            search_filter = build_tokenized_search(
                search_term=search,
                columns=[self.model.name, self.model.slug, self.model.description],
                match_all=True
            )
            if search_filter is not None:
                conditions.append(search_filter)

        # Exclude soft-deleted roles
        conditions.append(self.model.deleted_at.is_(None))

        # Count query
        count_stmt = select(func.count(self.model.id)).where(and_(*conditions))
        count_result = await self.session.execute(count_stmt)
        total_count = count_result.scalar() or 0

        # Calculate pagination
        total_pages = (total_count + page_size - 1) // page_size if page_size > 0 else 1
        offset = (page - 1) * page_size

        # Main query
        stmt = select(self.model).where(and_(*conditions)).order_by(self.model.name)

        # Optionally eager load permissions
        if load_permissions:
            stmt = stmt.options(
                selectinload(self.model.role_permissions).selectinload(RolePermission.permission)
            )

        stmt = stmt.offset(offset).limit(page_size)

        result = await self.session.execute(stmt)
        roles = list(result.scalars().unique().all() if load_permissions else result.scalars().all())

        return roles, total_count, total_pages

    async def create_with_permissions(
        self,
        name: str,
        slug: str,
        account_id: UUID,
        description: Optional[str] = None,
        permission_ids: Optional[List[UUID]] = None,
        **kwargs
    ) -> Role:
        """
        Create a role with initial permissions (account-level only).

        Args:
            name: Role display name
            slug: Role slug identifier
            account_id: Account ID for multi-tenancy
            description: Role description
            permission_ids: List of permission IDs to assign
            **kwargs: Additional role attributes

        Returns:
            Created role with permissions
        """
        # Create the role (account-level only)
        role = Role(
            name=name,
            slug=slug,
            description=description,
            account_id=account_id,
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

    async def remove_all_permissions(self, role_id: UUID) -> int:
        """
        Remove all permissions from a role.

        Args:
            role_id: Role ID

        Returns:
            Number of permissions removed
        """
        from sqlalchemy import delete as sql_delete

        stmt = sql_delete(RolePermission).where(RolePermission.role_id == role_id)
        result = await self.session.execute(stmt)
        await self.session.flush()

        return result.rowcount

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

    # Workspace and hierarchy methods removed - account-level only now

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
