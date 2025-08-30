"""
Role Service - Handles all role and permission management

Following the layered architecture:
- Router calls Service
- Service handles business logic
- Service calls Repository
- Service manages its own database sessions
"""

import logging
from typing import List, Optional, Tuple, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.utils.database import DatabaseContext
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
    """Service for managing roles and permissions - manages its own database sessions"""
    
    def __init__(self):
        """Initialize service without requiring a session"""
        pass
    
    # ==================== Role Management ====================
    
    async def list_roles(
        self,
        account_id: Optional[UUID] = None,
        include_system: bool = True
    ) -> List[Role]:
        """List all roles for an account"""
        try:
            async with DatabaseContext(async_session, "list_roles") as ctx:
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
                
                query = query.where(Role.deleted_at.is_(None))
                result = await ctx.session.execute(query)
                return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error listing roles: {e}")
            raise
    
    async def get_role(self, role_id: UUID) -> Optional[Role]:
        """Get a specific role by ID"""
        try:
            async with DatabaseContext(async_session, "get_role") as ctx:
                role_repo = RoleRepository(ctx.session)
                return await role_repo.get_by_id(role_id)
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
        """Create a new role with permissions"""
        try:
            async with DatabaseContext(async_session, "create_role") as ctx:
                # Check if role name already exists for this account
                existing = await ctx.session.execute(
                    select(Role).where(
                        and_(
                            Role.name == name,
                            Role.account_id == account_id,
                            Role.deleted_at.is_(None)
                        )
                    )
                )
                if existing.scalar_one_or_none():
                    raise DuplicateResourceException(f"Role '{name}' already exists")
                
                # Create the role
                role = Role(
                    name=name,
                    slug=name.lower().replace(' ', '_'),
                    description=description,
                    account_id=account_id,
                    created_by=created_by,
                    updated_by=created_by
                )
                
                ctx.session.add(role)
                
                # Add permissions if provided
                if permissions:
                    # Get permission entities
                    perm_result = await ctx.session.execute(
                        select(Permission).where(Permission.key.in_(permissions))
                    )
                    permission_entities = perm_result.scalars().all()
                    
                    # Create role-permission mappings
                    for permission in permission_entities:
                        role_permission = RolePermission(
                            role_id=role.id,
                            permission_id=permission.id
                        )
                        ctx.session.add(role_permission)
                
                await ctx.commit()
                
                # Refresh to get the complete role with permissions
                await ctx.session.refresh(role)
                
                logger.info(f"Created role: {role.name} ({role.id})")
                return role
            
        except DuplicateResourceException:
            raise
        except Exception as e:
            logger.error(f"Error creating role: {e}")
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
            async with DatabaseContext(async_session, "assign_role") as ctx:
                # Check if assignment already exists
                existing = await ctx.session.execute(
                    select(UserRole).where(
                        and_(
                            UserRole.user_id == user_id,
                            UserRole.role_id == role_id,
                            UserRole.scope == scope
                        )
                    )
                )
                if existing.scalar_one_or_none():
                    raise DuplicateResourceException("Role already assigned to user")
                
                # Create the assignment
                user_role = UserRole(
                    user_id=user_id,
                    role_id=role_id,
                    scope=scope,
                    workspace_id=workspace_id,
                    assigned_by=assigned_by,
                    assigned_at=datetime.utcnow()
                )
                
                ctx.session.add(user_role)
                await ctx.commit()
                
                logger.info(f"Assigned role {role_id} to user {user_id}")
                return user_role
                
        except DuplicateResourceException:
            raise
        except Exception as e:
            logger.error(f"Error assigning role: {e}")
            raise
    
    async def remove_role_from_user(
        self,
        user_id: UUID,
        role_id: UUID
    ) -> bool:
        """Remove a role from a user"""
        try:
            async with DatabaseContext(async_session, "remove_role") as ctx:
                result = await ctx.session.execute(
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
                
                await ctx.session.delete(user_role)
                await ctx.commit()
                
                logger.info(f"Removed role {role_id} from user {user_id}")
                return True
                
        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error removing role: {e}")
            raise
    
    async def get_user_roles(self, user_id: UUID) -> List[Role]:
        """Get all roles for a user"""
        try:
            async with DatabaseContext(async_session, "get_user_roles") as ctx:
                result = await ctx.session.execute(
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
    
    # ==================== Permission Management ====================
    
    async def list_permissions(self) -> List[Permission]:
        """List all available permissions"""
        try:
            async with DatabaseContext(async_session, "list_permissions") as ctx:
                result = await ctx.session.execute(
                    select(Permission).order_by(Permission.key)
                )
                return result.scalars().all()
                
        except Exception as e:
            logger.error(f"Error listing permissions: {e}")
            raise
    
    async def add_permission_to_role(
        self,
        role_id: UUID,
        permission_key: str
    ) -> bool:
        """Add a permission to a role"""
        try:
            async with DatabaseContext(async_session, "add_permission") as ctx:
                # Get the permission
                perm_result = await ctx.session.execute(
                    select(Permission).where(Permission.key == permission_key)
                )
                permission = perm_result.scalar_one_or_none()
                
                if not permission:
                    raise ResourceNotFoundException(f"Permission '{permission_key}' not found")
                
                # Check if already assigned
                existing = await ctx.session.execute(
                    select(RolePermission).where(
                        and_(
                            RolePermission.role_id == role_id,
                            RolePermission.permission_id == permission.id
                        )
                    )
                )
                
                if existing.scalar_one_or_none():
                    return False  # Already assigned
                
                # Create the assignment
                role_permission = RolePermission(
                    role_id=role_id,
                    permission_id=permission.id
                )
                ctx.session.add(role_permission)
                await ctx.commit()
                
                logger.info(f"Added permission '{permission_key}' to role {role_id}")
                return True
                
        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error adding permission to role: {e}")
            raise
    
    async def remove_permission_from_role(
        self,
        role_id: UUID,
        permission_key: str
    ) -> bool:
        """Remove a permission from a role"""
        try:
            async with DatabaseContext(async_session, "remove_permission") as ctx:
                # Get the permission
                perm_result = await ctx.session.execute(
                    select(Permission).where(Permission.key == permission_key)
                )
                permission = perm_result.scalar_one_or_none()
                
                if not permission:
                    raise ResourceNotFoundException(f"Permission '{permission_key}' not found")
                
                # Find and remove the assignment
                result = await ctx.session.execute(
                    select(RolePermission).where(
                        and_(
                            RolePermission.role_id == role_id,
                            RolePermission.permission_id == permission.id
                        )
                    )
                )
                role_permission = result.scalar_one_or_none()
                
                if not role_permission:
                    return False  # Not assigned
                
                await ctx.session.delete(role_permission)
                await ctx.commit()
                
                logger.info(f"Removed permission '{permission_key}' from role {role_id}")
                return True
                
        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error removing permission from role: {e}")
            raise