"""
Role Service - Handles all role and permission management

Following the layered architecture:
- Router calls Service
- Service handles business logic
- Service calls Repository
"""

import logging
from typing import List, Optional, Tuple, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.entities.core.rbac import Role, UserRole, Permission, RolePermission
from core_platform.repositories.core.role import RoleRepository
from core_platform.repositories.core.user_role import UserRoleRepository
from core_platform.repositories.core.permission import PermissionRepository
from core_platform.exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

logger = logging.getLogger(__name__)


class RoleService:
    """Service for managing roles and permissions"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.role_repo = RoleRepository(session)
        self.user_role_repo = UserRoleRepository(session)
        self.permission_repo = PermissionRepository(session)
    
    # ==================== Role Management ====================
    
    async def list_roles(
        self,
        account_id: Optional[UUID] = None,
        include_system: bool = True
    ) -> List[Role]:
        """List all roles for an account"""
        try:
            query = select(Role)
            
            if account_id:
                if include_system:
                    # Include both account-specific and system roles
                    query = query.where(
                        or_(
                            Role.account_id == account_id,
                            Role.is_system_role == True
                        )
                    )
                else:
                    # Only account-specific roles
                    query = query.where(Role.account_id == account_id)
            elif not include_system:
                # Exclude system roles if not specified
                query = query.where(Role.is_system_role == False)
            
            query = query.where(Role.is_active == True)
            result = await self.session.execute(query)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error listing roles: {e}")
            raise
    
    async def get_role(self, role_id: UUID) -> Optional[Role]:
        """Get a specific role by ID"""
        try:
            return await self.role_repo.get_by_id(role_id)
        except Exception as e:
            logger.error(f"Error getting role {role_id}: {e}")
            raise
    
    async def create_role(
        self,
        name: str,
        account_id: UUID,
        description: Optional[str] = None,
        permissions: List[str] = None,
        created_by: Optional[UUID] = None
    ) -> Role:
        """Create a new role"""
        try:
            # Check if role name already exists for this account
            existing = await self.session.execute(
                select(Role).where(
                    and_(
                        Role.name == name,
                        Role.account_id == account_id
                    )
                )
            )
            if existing.scalar_one_or_none():
                raise DuplicateResourceException(f"Role '{name}' already exists")
            
            # Create the role
            role = Role(
                name=name,
                description=description,
                account_id=account_id,
                permissions=permissions or [],
                is_system_role=False,
                is_active=True,
                created_by=created_by,
                updated_by=created_by
            )
            
            self.session.add(role)
            await self.session.commit()
            await self.session.refresh(role)
            
            logger.info(f"Created role: {role.name} ({role.id})")
            return role
            
        except DuplicateResourceException:
            raise
        except Exception as e:
            logger.error(f"Error creating role: {e}")
            await self.session.rollback()
            raise
    
    # ==================== User-Role Assignment ====================
    
    async def assign_role_to_user(
        self,
        user_id: UUID,
        role_id: UUID,
        scope: str = "account",
        workspace_id: Optional[UUID] = None,
        assigned_by: Optional[UUID] = None
    ) -> UserRole:
        """Assign a role to a user"""
        try:
            # Check if assignment already exists
            existing = await self.session.execute(
                select(UserRole).where(
                    and_(
                        UserRole.user_id == user_id,
                        UserRole.role_id == role_id
                    )
                )
            )
            if existing.scalar_one_or_none():
                raise DuplicateResourceException("Role already assigned to user")
            
            # Create assignment
            user_role = UserRole(
                user_id=user_id,
                role_id=role_id,
                scope=scope,
                workspace_id=workspace_id,
                assigned_by=assigned_by,
                assigned_at=datetime.utcnow()
            )
            
            self.session.add(user_role)
            await self.session.commit()
            
            logger.info(f"Assigned role {role_id} to user {user_id}")
            return user_role
            
        except DuplicateResourceException:
            raise
        except Exception as e:
            logger.error(f"Error assigning role: {e}")
            await self.session.rollback()
            raise
    
    async def remove_role_from_user(
        self,
        user_id: UUID,
        role_id: UUID
    ) -> bool:
        """Remove a role from a user"""
        try:
            result = await self.session.execute(
                select(UserRole).where(
                    and_(
                        UserRole.user_id == user_id,
                        UserRole.role_id == role_id
                    )
                )
            )
            user_role = result.scalar_one_or_none()
            
            if not user_role:
                raise ResourceNotFoundException("Role assignment not found")
            
            await self.session.delete(user_role)
            await self.session.commit()
            
            logger.info(f"Removed role {role_id} from user {user_id}")
            return True
            
        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error removing role: {e}")
            await self.session.rollback()
            raise
    
    async def get_user_roles(self, user_id: UUID) -> List[Role]:
        """Get all roles for a user"""
        try:
            from sqlalchemy.orm import selectinload
            
            result = await self.session.execute(
                select(Role)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user_id)
                .where(Role.deleted_at.is_(None))  # Check for soft-deleted roles
                .options(
                    selectinload(Role.role_permissions).selectinload(RolePermission.permission)
                )
            )
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error getting user roles: {e}")
            raise
    
    # ==================== Permission Checking ====================
    
    async def check_user_permission(
        self,
        user_id: UUID,
        permission_key: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[UUID] = None
    ) -> Tuple[bool, List[str], str]:
        """
        Check if a user has a specific permission
        
        Returns:
            Tuple of (has_permission, role_names, message)
        """
        try:
            # Get user's roles
            user_roles = await self.get_user_roles(user_id)
            
            if not user_roles:
                return False, [], "User has no roles assigned"
            
            # Check if any role has the permission
            role_names = []
            for role in user_roles:
                role_names.append(role.name)
                
                # Check if role has the permission
                permission_keys = [p.key for p in (role.permissions or [])]
                if permission_key in permission_keys:
                    logger.info(f"User {user_id} has permission '{permission_key}' via role '{role.name}'")
                    return True, role_names, f"Permission granted via role: {role.name}"
                
                # Check for wildcard permissions (e.g., "proposal.*" matches "proposal.create")
                for perm in (role.permissions or []):
                    if perm.key.endswith(".*"):
                        prefix = perm.key[:-2]
                        if permission_key.startswith(prefix + "."):
                            logger.info(f"User {user_id} has permission '{permission_key}' via wildcard '{perm.key}' in role '{role.name}'")
                            return True, role_names, f"Permission granted via wildcard in role: {role.name}"
            
            return False, role_names, f"Permission '{permission_key}' not found in user's roles"
            
        except Exception as e:
            logger.error(f"Error checking permission: {e}")
            return False, [], f"Error checking permission: {str(e)}"
    
    async def get_user_permissions(self, user_id: UUID) -> List[str]:
        """Get all permissions for a user"""
        try:
            user_roles = await self.get_user_roles(user_id)
            
            permissions = set()
            for role in user_roles:
                if role.permissions:
                    permissions.update(role.permissions)
            
            return list(permissions)
            
        except Exception as e:
            logger.error(f"Error getting user permissions: {e}")
            raise
    
    # ==================== Permission Management ====================
    
    async def add_permission_to_role(
        self,
        role_id: UUID,
        permission_key: str,
        updated_by: Optional[UUID] = None
    ) -> Role:
        """Add a permission to a role"""
        try:
            role = await self.get_role(role_id)
            if not role:
                raise ResourceNotFoundException(f"Role {role_id} not found")
            
            if not role.permissions:
                role.permissions = []
            
            if permission_key not in role.permissions:
                role.permissions.append(permission_key)
                role.updated_by = updated_by
                role.updated_at = datetime.utcnow()
                
                await self.session.commit()
                await self.session.refresh(role)
                
                logger.info(f"Added permission '{permission_key}' to role {role.name}")
            
            return role
            
        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error adding permission to role: {e}")
            await self.session.rollback()
            raise
    
    async def remove_permission_from_role(
        self,
        role_id: UUID,
        permission_key: str,
        updated_by: Optional[UUID] = None
    ) -> Role:
        """Remove a permission from a role"""
        try:
            role = await self.get_role(role_id)
            if not role:
                raise ResourceNotFoundException(f"Role {role_id} not found")
            
            if role.permissions and permission_key in role.permissions:
                role.permissions.remove(permission_key)
                role.updated_by = updated_by
                role.updated_at = datetime.utcnow()
                
                await self.session.commit()
                await self.session.refresh(role)
                
                logger.info(f"Removed permission '{permission_key}' from role {role.name}")
            
            return role
            
        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error removing permission from role: {e}")
            await self.session.rollback()
            raise