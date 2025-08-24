"""
Role repository for RBAC management.

Provides comprehensive role and permission management with audit trail.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID

from sqlalchemy import select, exists, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from .audited import AuditedRepository
from core_platform.entities.core.rbac import Role, Permission, RolePermission, UserRole
from core_platform.entities.core.user import User
from core_platform.entities.mixins.audit import AuditAction


class RoleRepository(AuditedRepository[Role]):
    """
    Production-ready role repository for RBAC.
    
    Features:
    - Role management with permissions
    - User role assignments with scoping
    - Full audit trail for security compliance
    - Soft delete for role recovery
    """
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """Initialize role repository with audit context."""
        super().__init__(
            model=Role,
            session=session,
            audit_enabled=True,  # Always audit RBAC changes
            current_user_id=current_user_id,
            request_id=request_id,
            session_id=session_id
        )
    
    async def get_by_slug(
        self,
        slug: str,
        include_permissions: bool = False
    ) -> Optional[Role]:
        """
        Get role by slug.
        
        Args:
            slug: Role slug (case-insensitive)
            include_permissions: Load role permissions
            
        Returns:
            Role or None
        """
        stmt = select(Role).where(
            func.lower(Role.slug) == slug.lower()
        )
        
        # Apply soft delete filter
        stmt = self._apply_soft_delete_filter(stmt)
        
        if include_permissions:
            stmt = stmt.options(
                selectinload(Role.role_permissions).selectinload(RolePermission.permission)
            )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create_with_permissions(
        self,
        role_data: Dict[str, Any],
        permission_ids: List[UUID]
    ) -> Role:
        """
        Create role with initial permissions.
        
        Args:
            role_data: Role creation data
            permission_ids: List of permission IDs to assign
            
        Returns:
            Created role with permissions
        """
        # Create the role
        role = await self.create(**role_data)
        
        # Assign permissions
        if permission_ids:
            await self.assign_permissions(role.id, permission_ids)
        
        # Reload with permissions
        await self.session.refresh(role)
        stmt = select(Role).where(Role.id == role.id).options(
            selectinload(Role.role_permissions).selectinload(RolePermission.permission)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()
    
    async def assign_permissions(
        self,
        role_id: UUID,
        permission_ids: List[UUID],
        replace: bool = False
    ) -> Role:
        """
        Assign permissions to a role.
        
        Args:
            role_id: Role ID
            permission_ids: Permission IDs to assign
            replace: Replace existing permissions (True) or add to them (False)
            
        Returns:
            Updated role
        """
        role = await self.get_by_id(role_id)
        if not role:
            raise ValueError(f"Role {role_id} not found")
        
        if replace:
            # Remove existing permissions
            stmt = select(RolePermission).where(RolePermission.role_id == role_id)
            result = await self.session.execute(stmt)
            existing = result.scalars().all()
            for rp in existing:
                await self.session.delete(rp)
        
        # Get current permissions to avoid duplicates
        stmt = select(RolePermission.permission_id).where(RolePermission.role_id == role_id)
        result = await self.session.execute(stmt)
        existing_permission_ids = set(result.scalars().all())
        
        # Add new permissions
        for permission_id in permission_ids:
            if permission_id not in existing_permission_ids:
                rp = RolePermission(
                    role_id=role_id,
                    permission_id=permission_id,
                    created_by=self.current_user_id
                )
                self.session.add(rp)
        
        await self.flush()
        
        # Audit the permission assignment
        await self._create_audit_log(
            entity=role,
            action=AuditAction.UPDATE,
            reason="Permissions updated",
            new_values={"permissions": [str(pid) for pid in permission_ids]}
        )
        
        return role
    
    async def remove_permissions(
        self,
        role_id: UUID,
        permission_ids: List[UUID]
    ) -> Role:
        """
        Remove permissions from a role.
        
        Args:
            role_id: Role ID
            permission_ids: Permission IDs to remove
            
        Returns:
            Updated role
        """
        role = await self.get_by_id(role_id)
        if not role:
            raise ValueError(f"Role {role_id} not found")
        
        # Remove specified permissions
        stmt = select(RolePermission).where(
            and_(
                RolePermission.role_id == role_id,
                RolePermission.permission_id.in_(permission_ids)
            )
        )
        result = await self.session.execute(stmt)
        role_permissions = result.scalars().all()
        
        for rp in role_permissions:
            await self.session.delete(rp)
        
        await self.flush()
        
        # Audit the permission removal
        await self._create_audit_log(
            entity=role,
            action=AuditAction.UPDATE,
            reason="Permissions removed",
            old_values={"removed_permissions": [str(pid) for pid in permission_ids]}
        )
        
        return role
    
    async def get_role_permissions(self, role_id: UUID) -> List[Permission]:
        """
        Get all permissions for a role.
        
        Args:
            role_id: Role ID
            
        Returns:
            List of permissions
        """
        stmt = (
            select(Permission)
            .join(RolePermission)
            .where(RolePermission.role_id == role_id)
        )
        
        # Apply soft delete filter to permissions
        if hasattr(Permission, "deleted_at"):
            stmt = stmt.where(Permission.deleted_at.is_(None))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_users_with_role(
        self,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> List[User]:
        """
        Get all users assigned to a role.
        
        Args:
            role_id: Role ID
            account_id: Filter by account scope
            workspace_id: Filter by workspace scope
            
        Returns:
            List of users with this role
        """
        stmt = (
            select(User)
            .join(UserRole)
            .where(UserRole.role_id == role_id)
        )
        
        # Apply scope filters
        if account_id:
            stmt = stmt.where(UserRole.account_id == account_id)
        if workspace_id:
            stmt = stmt.where(UserRole.workspace_id == workspace_id)
        
        # Apply soft delete filters
        if hasattr(User, "deleted_at"):
            stmt = stmt.where(User.deleted_at.is_(None))
        if hasattr(UserRole, "deleted_at"):
            stmt = stmt.where(UserRole.deleted_at.is_(None))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def find_roles_by_permission(
        self,
        permission_key: str
    ) -> List[Role]:
        """
        Find all roles that have a specific permission.
        
        Args:
            permission_key: Permission key to search for
            
        Returns:
            List of roles with this permission
        """
        stmt = (
            select(Role)
            .join(RolePermission)
            .join(Permission)
            .where(func.lower(Permission.key) == permission_key.lower())
        )
        
        # Apply soft delete filters
        stmt = self._apply_soft_delete_filter(stmt)
        if hasattr(Permission, "deleted_at"):
            stmt = stmt.where(Permission.deleted_at.is_(None))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def clone_role(
        self,
        source_role_id: UUID,
        new_name: str,
        new_slug: str,
        new_description: Optional[str] = None
    ) -> Role:
        """
        Clone an existing role with all its permissions.
        
        Args:
            source_role_id: Role to clone from
            new_name: Name for new role
            new_slug: Slug for new role
            new_description: Description for new role
            
        Returns:
            Newly created role
        """
        # Get source role with permissions
        source_role = await self.get_by_id(source_role_id)
        if not source_role:
            raise ValueError(f"Source role {source_role_id} not found")
        
        # Get source permissions
        permissions = await self.get_role_permissions(source_role_id)
        permission_ids = [p.id for p in permissions]
        
        # Create new role
        role_data = {
            "name": new_name,
            "slug": new_slug,
            "description": new_description or f"Cloned from {source_role.name}",
            "created_by": self.current_user_id,
            "updated_by": self.current_user_id
        }
        
        new_role = await self.create_with_permissions(role_data, permission_ids)
        
        # Audit the clone operation
        await self._create_audit_log(
            entity=new_role,
            action=AuditAction.CREATE,
            reason=f"Cloned from role {source_role.slug}",
            new_values={"source_role_id": str(source_role_id)}
        )
        
        return new_role
    
    async def get_system_roles(self) -> List[Role]:
        """
        Get all system-defined roles (typically non-deletable).
        
        Returns:
            List of system roles
        """
        # System roles typically have specific slugs
        system_slugs = ["super_admin", "admin", "viewer", "guest"]
        
        stmt = select(Role).where(
            Role.slug.in_(system_slugs)
        )
        stmt = self._apply_soft_delete_filter(stmt)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def validate_role_assignment(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Validate if a role assignment is valid.
        
        Checks for conflicts and scope validity.
        
        Args:
            user_id: User to assign to
            role_id: Role to assign
            account_id: Account scope
            workspace_id: Workspace scope
            
        Returns:
            True if assignment is valid
        """
        # Check role exists
        role = await self.get_by_id(role_id)
        if not role:
            return False
        
        # Check for existing assignment
        stmt = select(exists().where(
            and_(
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
                UserRole.account_id == account_id,
                UserRole.workspace_id == workspace_id,
                UserRole.deleted_at.is_(None)
            )
        ))
        result = await self.session.execute(stmt)
        if result.scalar_one():
            return False  # Already assigned
        
        # Check scope validity (can't have both account and workspace)
        if account_id and workspace_id:
            return False
        
        return True