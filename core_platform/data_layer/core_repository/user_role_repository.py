"""
UserRole Repository - Data access layer for user-role assignments
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.core import UserRole, User, Role, Account, Workspace, RoleScope


class UserRoleRepository:
    """Repository for user-role assignment operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_by_id(self, user_role_id: UUID) -> Optional[UserRole]:
        """
        Get user-role assignment by ID.
        
        Args:
            user_role_id: UserRole ID
            
        Returns:
            UserRole if found, None otherwise
        """
        stmt = select(UserRole).where(
            UserRole.id == user_role_id
        ).options(
            selectinload(UserRole.user),
            selectinload(UserRole.role),
            selectinload(UserRole.account),
            selectinload(UserRole.workspace)
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_user_roles(
        self,
        user_id: UUID,
        scope: Optional[RoleScope] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> List[UserRole]:
        """
        Get all roles for a user, optionally filtered by scope.
        
        Args:
            user_id: User ID
            scope: Optional scope filter
            account_id: Optional account filter
            workspace_id: Optional workspace filter
            
        Returns:
            List of user roles
        """
        stmt = select(UserRole).where(
            UserRole.user_id == user_id
        )
        
        if scope:
            stmt = stmt.where(UserRole.scope == scope)
        
        if account_id:
            stmt = stmt.where(UserRole.account_id == account_id)
        
        if workspace_id:
            stmt = stmt.where(UserRole.workspace_id == workspace_id)
        
        stmt = stmt.options(
            selectinload(UserRole.role),
            selectinload(UserRole.account),
            selectinload(UserRole.workspace)
        )
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_role_users(
        self,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> List[UserRole]:
        """
        Get all users with a specific role.
        
        Args:
            role_id: Role ID
            account_id: Optional account filter
            workspace_id: Optional workspace filter
            
        Returns:
            List of user roles
        """
        stmt = select(UserRole).where(
            UserRole.role_id == role_id
        )
        
        if account_id:
            stmt = stmt.where(UserRole.account_id == account_id)
        
        if workspace_id:
            stmt = stmt.where(UserRole.workspace_id == workspace_id)
        
        stmt = stmt.options(
            selectinload(UserRole.user),
            selectinload(UserRole.account),
            selectinload(UserRole.workspace)
        )
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def assign_role(
        self,
        user_id: UUID,
        role_id: UUID,
        scope: RoleScope,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        assigned_by: Optional[UUID] = None,
        expires_at: Optional[datetime] = None
    ) -> UserRole:
        """
        Assign a role to a user.
        
        Args:
            user_id: User ID
            role_id: Role ID
            scope: Role scope
            account_id: Account ID (required for account/workspace scopes)
            workspace_id: Workspace ID (required for workspace scope)
            assigned_by: ID of user who assigned the role
            expires_at: Optional expiration time
            
        Returns:
            Created user-role assignment
            
        Raises:
            ValueError: If scope requirements not met or role already assigned
        """
        # Validate scope requirements
        if scope == RoleScope.GLOBAL:
            if account_id or workspace_id:
                raise ValueError("Global scope roles cannot have account or workspace")
        elif scope == RoleScope.ACCOUNT:
            if not account_id:
                raise ValueError("Account scope requires account_id")
            if workspace_id:
                raise ValueError("Account scope cannot have workspace_id")
        elif scope == RoleScope.WORKSPACE:
            if not account_id or not workspace_id:
                raise ValueError("Workspace scope requires both account_id and workspace_id")
        
        # Check if role is already assigned
        existing_stmt = select(UserRole).where(
            and_(
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
                UserRole.account_id == account_id if account_id else UserRole.account_id.is_(None),
                UserRole.workspace_id == workspace_id if workspace_id else UserRole.workspace_id.is_(None)
            )
        )
        existing = await self.session.execute(existing_stmt)
        if existing.scalar_one_or_none():
            raise ValueError("Role already assigned to user in this scope")
        
        user_role = UserRole(
            user_id=user_id,
            role_id=role_id,
            scope=scope,
            account_id=account_id,
            workspace_id=workspace_id,
            assigned_by=assigned_by,
            expires_at=expires_at
        )
        
        self.session.add(user_role)
        await self.session.commit()
        await self.session.refresh(user_role)
        
        return user_role
    
    async def revoke_role(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Revoke a role from a user.
        
        Args:
            user_id: User ID
            role_id: Role ID
            account_id: Optional account ID
            workspace_id: Optional workspace ID
            
        Returns:
            True if revoked, False if not found
        """
        stmt = delete(UserRole).where(
            and_(
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
                UserRole.account_id == account_id if account_id else UserRole.account_id.is_(None),
                UserRole.workspace_id == workspace_id if workspace_id else UserRole.workspace_id.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        return result.rowcount > 0
    
    async def revoke_all_roles(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> int:
        """
        Revoke all roles from a user in a specific scope.
        
        Args:
            user_id: User ID
            account_id: Optional account to revoke roles from
            workspace_id: Optional workspace to revoke roles from
            
        Returns:
            Number of roles revoked
        """
        stmt = delete(UserRole).where(UserRole.user_id == user_id)
        
        if account_id:
            stmt = stmt.where(UserRole.account_id == account_id)
        
        if workspace_id:
            stmt = stmt.where(UserRole.workspace_id == workspace_id)
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        return result.rowcount
    
    async def update_expiration(
        self,
        user_role_id: UUID,
        expires_at: Optional[datetime]
    ) -> Optional[UserRole]:
        """
        Update role assignment expiration.
        
        Args:
            user_role_id: UserRole ID
            expires_at: New expiration time (None to remove expiration)
            
        Returns:
            Updated user role if found
        """
        user_role = await self.get_by_id(user_role_id)
        if not user_role:
            return None
        
        user_role.expires_at = expires_at
        user_role.updated_at = datetime.now(timezone.utc)
        
        await self.session.commit()
        await self.session.refresh(user_role)
        
        return user_role
    
    async def get_expired_roles(self) -> List[UserRole]:
        """
        Get all expired role assignments.
        
        Returns:
            List of expired user roles
        """
        current_time = datetime.now(timezone.utc)
        stmt = select(UserRole).where(
            and_(
                UserRole.expires_at.isnot(None),
                UserRole.expires_at <= current_time
            )
        ).options(
            selectinload(UserRole.user),
            selectinload(UserRole.role)
        )
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def remove_expired_roles(self) -> int:
        """
        Remove all expired role assignments.
        
        Returns:
            Number of roles removed
        """
        current_time = datetime.now(timezone.utc)
        stmt = delete(UserRole).where(
            and_(
                UserRole.expires_at.isnot(None),
                UserRole.expires_at <= current_time
            )
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        return result.rowcount
    
    async def get_account_role_stats(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get role statistics for an account.
        
        Args:
            account_id: Account ID
            
        Returns:
            Dictionary with role statistics
        """
        # Count users per role
        role_user_counts = await self.session.execute(
            select(
                UserRole.role_id,
                Role.name,
                func.count(UserRole.user_id.distinct()).label('user_count')
            ).join(Role).where(
                UserRole.account_id == account_id
            ).group_by(UserRole.role_id, Role.name)
        )
        
        # Count total unique users
        total_users = await self.session.execute(
            select(func.count(UserRole.user_id.distinct())).where(
                UserRole.account_id == account_id
            )
        )
        
        return {
            "account_id": str(account_id),
            "total_users": total_users.scalar() or 0,
            "roles": [
                {
                    "role_id": str(row.role_id),
                    "role_name": row.name,
                    "user_count": row.user_count
                }
                for row in role_user_counts
            ]
        }
    
    async def check_user_permission(
        self,
        user_id: UUID,
        permission_slug: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if user has a specific permission through their roles.
        
        Args:
            user_id: User ID
            permission_slug: Permission slug to check
            account_id: Optional account context
            workspace_id: Optional workspace context
            
        Returns:
            True if user has permission, False otherwise
        """
        # Get user's roles in the specified context
        user_roles = await self.get_user_roles(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        # Check if any role has the permission
        for user_role in user_roles:
            if user_role.role:
                # This would need to check role.permissions relationship
                # Implementation depends on how permissions are structured
                pass
        
        return False
    
    async def transfer_roles(
        self,
        from_user_id: UUID,
        to_user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> int:
        """
        Transfer all roles from one user to another.
        
        Args:
            from_user_id: Source user ID
            to_user_id: Target user ID
            account_id: Optional account to limit transfer to
            workspace_id: Optional workspace to limit transfer to
            
        Returns:
            Number of roles transferred
        """
        # Get source user's roles
        source_roles = await self.get_user_roles(
            user_id=from_user_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        transferred = 0
        for role_assignment in source_roles:
            try:
                # Assign to target user
                await self.assign_role(
                    user_id=to_user_id,
                    role_id=role_assignment.role_id,
                    scope=role_assignment.scope,
                    account_id=role_assignment.account_id,
                    workspace_id=role_assignment.workspace_id,
                    assigned_by=role_assignment.assigned_by,
                    expires_at=role_assignment.expires_at
                )
                
                # Remove from source user
                await self.revoke_role(
                    user_id=from_user_id,
                    role_id=role_assignment.role_id,
                    account_id=role_assignment.account_id,
                    workspace_id=role_assignment.workspace_id
                )
                
                transferred += 1
            except ValueError:
                # Role already assigned to target user, skip
                continue
        
        return transferred