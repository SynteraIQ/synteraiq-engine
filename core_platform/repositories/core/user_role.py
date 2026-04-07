"""
User role repository for RBAC management.

Manages user-role assignments with scope support.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, exists, and_, or_, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from .audited import AuditedRepository
from core_platform.entities.core.rbac import UserRole, Role, Permission, RolePermission
from core_platform.entities.core.user import User
from core_platform.entities.mixins.audit import AuditAction


class UserRoleRepository(AuditedRepository[UserRole]):
    """
    Repository for user-role assignments.

    Features:
    - Scoped role assignments (global, account, workspace)
    - Role conflict detection
    - Permission aggregation
    - Full audit trail for compliance
    - Soft delete for assignment recovery
    """

    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """Initialize user role repository with audit context."""
        super().__init__(
            model=UserRole,
            session=session
        )
        # Store audit context for later use
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.session_id = session_id

    async def assign_role(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> UserRole:
        """
        Assign a role to a user with proper scope.

        Args:
            user_id: User to assign role to
            role_id: Role to assign
            account_id: Account scope (optional)
            workspace_id: Workspace scope (optional)
            reason: Reason for assignment (for audit)

        Returns:
            Created UserRole assignment

        Raises:
            ValueError: If assignment is invalid or conflicts exist
        """
        # Validate scope (can't have both account and workspace)
        if account_id and workspace_id:
            raise ValueError("Cannot assign role with both account and workspace scope")

        # Include soft-deleted rows so we can restore instead of violating uq_user_roles_assignment
        existing = await self.get_user_role(
            user_id=user_id,
            role_id=role_id,
            account_id=account_id,
            workspace_id=workspace_id,
            include_deleted=True,
        )

        if existing:
            if existing.deleted_at:
                restored = await self.restore(existing.id)
                if not restored:
                    raise ValueError("Failed to restore soft-deleted role assignment")
                if self.current_user_id is not None:
                    restored.assigned_by = self.current_user_id
                    restored.updated_by = self.current_user_id
                restored.assigned_at = datetime.now(timezone.utc)
                await self.flush()
                return restored
            return existing

        # Derive scope fields
        if account_id and not workspace_id:
            scope_type = "account"
            scope_id = account_id
        elif workspace_id and not account_id:
            scope_type = "workspace"
            scope_id = workspace_id
        else:
            # Default to account scope if only role_id/user_id provided without explicit scope
            # In practice, callers must pass one of account_id or workspace_id
            scope_type = "account"
            scope_id = account_id

        # Create new assignment (populate both new scope fields and legacy fields)
        user_role = await self.create(
            user_id=user_id,
            role_id=role_id,
            scope_type=scope_type,
            scope_id=scope_id,
            account_id=account_id,
            workspace_id=workspace_id,
            created_by=self.current_user_id,
            updated_by=self.current_user_id
        )

        # TODO: Implement audit logging
        # audit_logger.log(action=AuditAction.CREATE, entity_type="user_role", entity_id=user_role.id)

        self.logger.info(
            f"Assigned role {role_id} to user {user_id} "
            f"(scope: {self._get_scope_string(account_id, workspace_id)})"
        )

        return user_role

    async def remove_role(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None,
        hard_delete: bool = False
    ) -> bool:
        """
        Remove a role from a user.

        Args:
            user_id: User to remove role from
            role_id: Role to remove
            account_id: Account scope
            workspace_id: Workspace scope
            reason: Reason for removal (for audit)
            hard_delete: Permanently delete (True) or soft delete (False)

        Returns:
            True if removed, False if not found
        """
        user_role = await self.get_user_role(
            user_id=user_id,
            role_id=role_id,
            account_id=account_id,
            workspace_id=workspace_id
        )

        if not user_role:
            return False

        if hard_delete:
            await self.session.delete(user_role)
        else:
            await self.soft_delete(user_role.id, reason or "Role removed")

        await self.flush()

        self.logger.info(
            f"Removed role {role_id} from user {user_id} "
            f"(scope: {self._get_scope_string(account_id, workspace_id)})"
        )

        return True

    async def get_user_role(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,  # Deprecated: kept for compatibility
        include_deleted: bool = False
    ) -> Optional[UserRole]:
        """
        Get a specific user-role assignment (account-scoped only).

        Args:
            user_id: User ID
            role_id: Role ID
            account_id: Account scope (required for non-None assignments)
            workspace_id: DEPRECATED - ignored (roles are account-scoped only)
            include_deleted: Include soft-deleted assignments

        Returns:
            UserRole or None
        """
        conditions = [
            UserRole.user_id == user_id,
            UserRole.role_id == role_id
        ]

        # Account-scoped only
        if account_id:
            conditions.append(UserRole.account_id == account_id)

        stmt = select(UserRole).where(and_(*conditions))

        if not include_deleted:
            stmt = self._apply_soft_delete_filter(stmt)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_roles(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,  # Deprecated: kept for compatibility
        include_inherited: bool = True
    ) -> List[Role]:
        """
        Get all roles for a user (account-scoped only).

        Note: workspace_id parameter is deprecated but kept for backward compatibility.
        All roles are now account-scoped only.

        Args:
            user_id: User ID
            account_id: Filter by account (optional)
            workspace_id: DEPRECATED - ignored (roles are account-scoped only)
            include_inherited: Include higher-scope roles (deprecated, no effect)

        Returns:
            List of roles for the user in the specified account
        """
        conditions = [UserRole.user_id == user_id]

        # Simplified logic: roles are account-scoped only
        if account_id:
            conditions.append(UserRole.account_id == account_id)

        stmt = (
            select(Role)
            .join(UserRole)
            .where(and_(*conditions))
            .options(
                selectinload(Role.role_permissions).selectinload(RolePermission.permission)
            )
        )

        # Apply soft delete filters
        stmt = stmt.where(UserRole.deleted_at.is_(None))
        if hasattr(Role, "deleted_at"):
            stmt = stmt.where(Role.deleted_at.is_(None))

        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())

    async def get_user_role_assignments(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None
    ) -> List[tuple[UserRole, Role]]:
        """
        Get user roles WITH assignment metadata (for services that need UserRole info).

        Args:
            user_id: User ID
            account_id: Filter by account (optional)

        Returns:
            List of (UserRole, Role) tuples
        """
        conditions = [UserRole.user_id == user_id]

        if account_id:
            conditions.append(UserRole.account_id == account_id)

        stmt = (
            select(UserRole, Role)
            .join(Role, UserRole.role_id == Role.id)
            .where(and_(*conditions))
            .where(UserRole.deleted_at.is_(None))
            .where(Role.deleted_at.is_(None))
            .options(
                selectinload(Role.role_permissions).selectinload(RolePermission.permission)
            )
        )

        result = await self.session.execute(stmt)
        return list(result.all())

    async def get_role_user_assignments(
        self,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        limit: int = 100,
        offset: int = 0
    ) -> tuple[List[tuple[UserRole, Any]], int]:
        """
        Get users WITH assignment metadata for a role (paginated).

        Args:
            role_id: Role ID
            account_id: Filter by account (optional)
            limit: Max results
            offset: Offset for pagination

        Returns:
            Tuple of (List of (UserRole, User) tuples, total_count)
        """
        from core_platform.entities.core.user import User

        conditions = [UserRole.role_id == role_id]

        if account_id:
            conditions.append(UserRole.account_id == account_id)

        stmt = (
            select(UserRole, User)
            .join(User, UserRole.user_id == User.id)
            .where(and_(*conditions))
            .where(UserRole.deleted_at.is_(None))
            .where(User.deleted_at.is_(None))
        )

        # Get total count
        count_stmt = select(func.count()).select_from(
            select(UserRole.id)
            .join(User, UserRole.user_id == User.id)
            .where(and_(*conditions))
            .where(UserRole.deleted_at.is_(None))
            .where(User.deleted_at.is_(None))
            .subquery()
        )
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # Apply pagination
        stmt = stmt.offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        assignments = list(result.all())

        return assignments, total

    async def get_user_permissions(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> List[Permission]:
        """
        Get all permissions for a user (aggregated from all roles).

        Args:
            user_id: User ID
            account_id: Account context
            workspace_id: Workspace context

        Returns:
            List of unique permissions
        """
        # Get all applicable roles
        roles = await self.get_user_roles(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            include_inherited=True
        )

        # Aggregate permissions from all roles
        permissions = set()
        for role in roles:
            for rp in role.role_permissions:
                if rp.permission and not getattr(rp.permission, "deleted_at", None):
                    permissions.add(rp.permission)

        return list(permissions)

    async def has_permission(
        self,
        user_id: UUID,
        permission_key: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if a user has a specific permission.

        Args:
            user_id: User ID
            permission_key: Permission key to check
            account_id: Account context
            workspace_id: Workspace context

        Returns:
            True if user has permission
        """
        permissions = await self.get_user_permissions(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id
        )

        # Check exact match or wildcard
        permission_key_lower = permission_key.lower()
        for perm in permissions:
            if perm.key == permission_key_lower:
                return True
            # Check for wildcard permissions (e.g., "capex.*" matches "capex.create")
            if perm.key.endswith(".*"):
                prefix = perm.key[:-2]
                if permission_key_lower.startswith(prefix + "."):
                    return True

        return False

    async def get_users_by_role(
        self,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None  # Deprecated: kept for compatibility
    ) -> List[User]:
        """
        Get all users with a specific role (account-scoped only).

        Args:
            role_id: Role ID
            account_id: Filter by account
            workspace_id: DEPRECATED - ignored (roles are account-scoped only)

        Returns:
            List of users
        """
        conditions = [UserRole.role_id == role_id]

        if account_id:
            conditions.append(UserRole.account_id == account_id)

        stmt = (
            select(User)
            .join(UserRole)
            .where(and_(*conditions))
        )

        # Apply soft delete filters
        stmt = stmt.where(UserRole.deleted_at.is_(None))
        if hasattr(User, "deleted_at"):
            stmt = stmt.where(User.deleted_at.is_(None))

        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())

    async def bulk_assign_role(
        self,
        user_ids: List[UUID],
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> List[UserRole]:
        """
        Assign a role to multiple users at once.

        Args:
            user_ids: List of user IDs
            role_id: Role to assign
            account_id: Account scope
            workspace_id: Workspace scope
            reason: Reason for assignment

        Returns:
            List of created assignments
        """
        assignments = []

        for user_id in user_ids:
            try:
                assignment = await self.assign_role(
                    user_id=user_id,
                    role_id=role_id,
                    account_id=account_id,
                    workspace_id=workspace_id,
                    reason=reason
                )
                assignments.append(assignment)
            except ValueError as e:
                self.logger.warning(f"Failed to assign role to user {user_id}: {e}")

        if assignments:
            await self.flush()
            self.logger.info(f"Bulk assigned role {role_id} to {len(assignments)} users")

        return assignments

    async def transfer_roles(
        self,
        from_user_id: UUID,
        to_user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> int:
        """
        Transfer all roles from one user to another.

        Args:
            from_user_id: Source user
            to_user_id: Target user
            account_id: Limit to account scope
            workspace_id: Limit to workspace scope
            reason: Reason for transfer

        Returns:
            Number of roles transferred
        """
        # Get source user's roles
        conditions = [
            UserRole.user_id == from_user_id,
            UserRole.deleted_at.is_(None)
        ]

        if account_id:
            conditions.append(UserRole.account_id == account_id)
        # workspace_id is ignored - roles are account-scoped only

        stmt = select(UserRole).where(and_(*conditions))
        result = await self.session.execute(stmt)
        source_roles = result.scalars().all()

        transferred = 0
        for user_role in source_roles:
            # Check if target already has this role
            existing = await self.get_user_role(
                user_id=to_user_id,
                role_id=user_role.role_id,
                account_id=user_role.account_id
            )

            if not existing:
                # Assign to target
                await self.assign_role(
                    user_id=to_user_id,
                    role_id=user_role.role_id,
                    account_id=user_role.account_id,
                    reason=reason or f"Transferred from user {from_user_id}"
                )
                transferred += 1

            # Remove from source
            await self.soft_delete(
                user_role.id,
                reason=reason or f"Transferred to user {to_user_id}"
            )

        if transferred:
            await self.flush()
            self.logger.info(f"Transferred {transferred} roles from {from_user_id} to {to_user_id}")

        return transferred

    async def count_users_per_role(self, role_ids: List[UUID]) -> Dict[UUID, int]:
        """
        Count users for multiple roles efficiently in a single query.

        Args:
            role_ids: List of role IDs to count users for

        Returns:
            Dictionary mapping role_id to user count
        """
        if not role_ids:
            return {}

        stmt = select(
            UserRole.role_id,
            func.count(UserRole.user_id).label('user_count')
        ).where(
            UserRole.role_id.in_(role_ids),
            UserRole.deleted_at.is_(None)
        ).group_by(UserRole.role_id)

        result = await self.session.execute(stmt)

        # Convert to dictionary
        user_counts = {}
        for row in result:
            user_counts[row.role_id] = row.user_count

        return user_counts

    async def get_user_ids_by_role_slug(
        self,
        role_slug: str,
        account_id: UUID
    ) -> List[UUID]:
        """
        Get user IDs with a specific role by role slug.

        Args:
            role_slug: Role slug (e.g., "admin", "finance_manager")
            account_id: Account ID

        Returns:
            List of user IDs
        """
        stmt = (
            select(UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                and_(
                    Role.slug == role_slug,
                    UserRole.account_id == account_id,
                    Role.is_active == True,
                    UserRole.deleted_at == None
                )
            )
        )

        result = await self.session.execute(stmt)
        return [row[0] for row in result.all()]

    def _get_scope_string(
        self,
        account_id: Optional[UUID],
        workspace_id: Optional[UUID]
    ) -> str:
        """Get human-readable scope string."""
        if workspace_id:
            return f"workspace:{workspace_id}"
        elif account_id:
            return f"account:{account_id}"
        else:
            return "global"
