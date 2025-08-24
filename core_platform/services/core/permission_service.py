"""
Permission checking and management service.

Provides centralized permission checking across the platform.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Set
from uuid import UUID
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.rbac import Permission, Role, RolePermission, UserRole
from core_platform.entities.core.user import User
from core_platform.repositories import PermissionRepository
from core_platform.repositories import UserRoleRepository
# RoleRepository not needed - using UserRoleRepository for role operations
from core_platform.exceptions import (
    ResourceNotFoundException,
    UnauthorizedException,
    ValidationException
)
from core_platform.utils.database import DatabaseContext
from core_platform.utils.logging import get_logger, LogContext, log_timing
from core_platform.utils.transaction import TransactionMode
from ..base_service import BaseService
from ..audit_service import AuditService, AuditSeverity

logger = get_logger(__name__)


class PermissionService(BaseService):
    """
    Centralized permission management and checking service.
    
    Features:
    - Permission checking with caching
    - Hierarchical permission support
    - Wildcard permission matching
    - Scope-aware permission checks
    - Permission inheritance
    - Audit trail for permission changes
    """
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None
    ):
        """
        Initialize permission service.
        
        Args:
            session: Async database session
            current_user_id: ID of the current user
            request_id: Request ID for tracing
        """
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.log_context = LogContext(
            service="PermissionService",
            request_id=request_id,
            user_id=str(current_user_id) if current_user_id else None
        )
        
        # Cache for permission checks (cleared on updates)
        self._permission_cache: Dict[str, bool] = {}
    
    @log_timing("check_permission")
    async def check_permission(
        self,
        permission_key: str,
        *,
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        raise_on_denied: bool = False
    ) -> bool:
        """
        Check if a user has a specific permission.
        
        Args:
            permission_key: Permission to check (e.g., "capex.create")
            user_id: User to check (defaults to current user)
            account_id: Account context for scoped permissions
            workspace_id: Workspace context for scoped permissions
            raise_on_denied: Raise UnauthorizedException if denied
            
        Returns:
            True if permission granted, False otherwise
            
        Raises:
            UnauthorizedException: If raise_on_denied and permission denied
        """
        with self.log_context:
            if not user_id:
                user_id = self.current_user_id
            
            if not user_id:
                if raise_on_denied:
                    raise UnauthorizedException("No user context for permission check")
                return False
            
            # Check cache
            cache_key = f"{user_id}:{permission_key}:{account_id}:{workspace_id}"
            if cache_key in self._permission_cache:
                result = self._permission_cache[cache_key]
                if not result and raise_on_denied:
                    raise UnauthorizedException(f"Permission denied: {permission_key}")
                return result
            
            logger.debug(
                f"Checking permission {permission_key} for user {user_id}",
                extra={
                    "account_id": str(account_id) if account_id else None,
                    "workspace_id": str(workspace_id) if workspace_id else None
                }
            )
            
            async with DatabaseContext(self.session, mode=TransactionMode.READ_ONLY) as db_session:
                user_role_repo = UserRoleRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                # Check if user has permission
                has_permission = await user_role_repo.has_permission(
                    user_id=user_id,
                    permission_key=permission_key,
                    account_id=account_id,
                    workspace_id=workspace_id
                )
                
                # Cache the result
                self._permission_cache[cache_key] = has_permission
                
                if not has_permission and raise_on_denied:
                    logger.warning(
                        f"Permission denied for user {user_id}: {permission_key}"
                    )
                    raise UnauthorizedException(f"Permission denied: {permission_key}")
                
                return has_permission
    
    @log_timing("check_any_permission")
    async def check_any_permission(
        self,
        permission_keys: List[str],
        *,
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if a user has ANY of the specified permissions.
        
        Args:
            permission_keys: List of permissions to check
            user_id: User to check
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            True if user has at least one permission
        """
        with self.log_context:
            for permission_key in permission_keys:
                if await self.check_permission(
                    permission_key,
                    user_id=user_id,
                    account_id=account_id,
                    workspace_id=workspace_id
                ):
                    return True
            return False
    
    @log_timing("check_all_permissions")
    async def check_all_permissions(
        self,
        permission_keys: List[str],
        *,
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if a user has ALL of the specified permissions.
        
        Args:
            permission_keys: List of permissions to check
            user_id: User to check
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            True if user has all permissions
        """
        with self.log_context:
            for permission_key in permission_keys:
                if not await self.check_permission(
                    permission_key,
                    user_id=user_id,
                    account_id=account_id,
                    workspace_id=workspace_id
                ):
                    return False
            return True
    
    @log_timing("get_user_permissions")
    async def get_user_permissions(
        self,
        user_id: Optional[UUID] = None,
        *,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        include_inherited: bool = True
    ) -> List[Permission]:
        """
        Get all permissions for a user.
        
        Args:
            user_id: User ID (defaults to current user)
            account_id: Account context
            workspace_id: Workspace context
            include_inherited: Include inherited permissions
            
        Returns:
            List of permissions
        """
        with self.log_context:
            if not user_id:
                user_id = self.current_user_id
            
            if not user_id:
                return []
            
            logger.info(f"Getting permissions for user {user_id}")
            
            async with DatabaseContext(self.session, mode=TransactionMode.READ_ONLY) as db_session:
                user_role_repo = UserRoleRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                permissions = await user_role_repo.get_user_permissions(
                    user_id=user_id,
                    account_id=account_id,
                    workspace_id=workspace_id
                )
                
                logger.info(f"User {user_id} has {len(permissions)} permissions")
                return permissions
    
    @log_timing("get_user_roles")
    async def get_user_roles(
        self,
        user_id: Optional[UUID] = None,
        *,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        include_inherited: bool = True
    ) -> List[Role]:
        """
        Get all roles for a user.
        
        Args:
            user_id: User ID (defaults to current user)
            account_id: Account context
            workspace_id: Workspace context
            include_inherited: Include inherited roles
            
        Returns:
            List of roles
        """
        with self.log_context:
            if not user_id:
                user_id = self.current_user_id
            
            if not user_id:
                return []
            
            logger.info(f"Getting roles for user {user_id}")
            
            async with DatabaseContext(self.session, mode=TransactionMode.READ_ONLY) as db_session:
                user_role_repo = UserRoleRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                roles = await user_role_repo.get_user_roles(
                    user_id=user_id,
                    account_id=account_id,
                    workspace_id=workspace_id,
                    include_inherited=include_inherited
                )
                
                logger.info(f"User {user_id} has {len(roles)} roles")
                return roles
    
    @log_timing("create_permission")
    async def create_permission(
        self,
        *,
        key: str,
        name: str,
        description: Optional[str] = None,
        category: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Permission:
        """
        Create a new permission.
        
        Args:
            key: Permission key (e.g., "capex.create")
            name: Human-readable name
            description: Permission description
            category: Permission category for grouping
            metadata: Additional metadata
            
        Returns:
            Created permission
            
        Raises:
            ValidationException: Invalid permission key
            DuplicateResourceException: Permission already exists
        """
        with self.log_context:
            logger.info(f"Creating permission: {key}")
            
            # Validate permission key format
            if not self._validate_permission_key(key):
                raise ValidationException(
                    f"Invalid permission key format: {key}. "
                    "Use lowercase with dots (e.g., 'module.action')"
                )
            
            async with DatabaseContext(self.session) as db_session:
                permission_repo = PermissionRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                permission = await permission_repo.create(
                    key=key.lower(),
                    name=name,
                    description=description,
                    category=category,
                    metadata=metadata or {},
                    created_by=self.current_user_id,
                    updated_by=self.current_user_id
                )
                
                await db_session.commit()
                
                # Clear cache
                self._permission_cache.clear()
                
                logger.info(f"Permission created: {key}")
                return permission
    
    @log_timing("bulk_create_permissions")
    async def bulk_create_permissions(
        self,
        permissions: List[Dict[str, Any]]
    ) -> List[Permission]:
        """
        Create multiple permissions at once.
        
        Args:
            permissions: List of permission definitions
            
        Returns:
            List of created permissions
        """
        with self.log_context:
            logger.info(f"Creating {len(permissions)} permissions")
            
            created = []
            for perm_data in permissions:
                try:
                    permission = await self.create_permission(**perm_data)
                    created.append(permission)
                except Exception as e:
                    logger.warning(f"Failed to create permission {perm_data.get('key')}: {e}")
            
            logger.info(f"Created {len(created)} permissions")
            return created
    
    @log_timing("get_permission_hierarchy")
    async def get_permission_hierarchy(
        self,
        root_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get permission hierarchy structure.
        
        Args:
            root_key: Root permission key to start from
            
        Returns:
            Hierarchical permission structure
        """
        with self.log_context:
            logger.info(f"Getting permission hierarchy from {root_key or 'root'}")
            
            async with DatabaseContext(self.session, mode=TransactionMode.READ_ONLY) as db_session:
                permission_repo = PermissionRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                if root_key:
                    permissions = await permission_repo.get_by_prefix(root_key)
                else:
                    permissions = await permission_repo.list()
                
                # Build hierarchy
                hierarchy = {}
                for perm in permissions:
                    parts = perm.key.split('.')
                    current = hierarchy
                    
                    for i, part in enumerate(parts):
                        if part not in current:
                            current[part] = {
                                "_meta": {
                                    "key": '.'.join(parts[:i+1]),
                                    "name": perm.name if i == len(parts) - 1 else part,
                                    "description": perm.description if i == len(parts) - 1 else None
                                }
                            }
                        current = current[part]
                
                return hierarchy
    
    @log_timing("check_role_permission")
    async def check_role_permission(
        self,
        role_id: UUID,
        permission_key: str
    ) -> bool:
        """
        Check if a role has a specific permission.
        
        Args:
            role_id: Role ID
            permission_key: Permission key
            
        Returns:
            True if role has permission
        """
        with self.log_context:
            async with DatabaseContext(self.session, mode=TransactionMode.READ_ONLY) as db_session:
                role_repo = RoleRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                permissions = await role_repo.get_role_permissions(role_id)
                
                # Check for exact match or wildcard
                permission_key_lower = permission_key.lower()
                for perm in permissions:
                    if perm.key == permission_key_lower:
                        return True
                    # Check wildcard permissions
                    if perm.key.endswith('.*'):
                        prefix = perm.key[:-2]
                        if permission_key_lower.startswith(prefix + '.'):
                            return True
                
                return False
    
    @log_timing("get_effective_permissions")
    async def get_effective_permissions(
        self,
        user_id: Optional[UUID] = None,
        *,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, bool]:
        """
        Get all effective permissions for a user as a flat dictionary.
        
        Args:
            user_id: User ID
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            Dictionary of permission keys to granted status
        """
        with self.log_context:
            if not user_id:
                user_id = self.current_user_id
            
            permissions = await self.get_user_permissions(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id
            )
            
            # Build effective permissions including wildcards
            effective = {}
            wildcard_prefixes = []
            
            for perm in permissions:
                if perm.key.endswith('.*'):
                    wildcard_prefixes.append(perm.key[:-2])
                else:
                    effective[perm.key] = True
            
            # Get all permissions to check against wildcards
            async with DatabaseContext(self.session, mode=TransactionMode.READ_ONLY) as db_session:
                permission_repo = PermissionRepository(
                    db_session,
                    current_user_id=self.current_user_id,
                    request_id=self.request_id
                )
                
                all_permissions = await permission_repo.list()
                
                for perm in all_permissions:
                    if perm.key not in effective:
                        # Check if covered by wildcard
                        for prefix in wildcard_prefixes:
                            if perm.key.startswith(prefix + '.'):
                                effective[perm.key] = True
                                break
                        else:
                            effective[perm.key] = False
            
            return effective
    
    def _validate_permission_key(self, key: str) -> bool:
        """
        Validate permission key format.
        
        Args:
            key: Permission key to validate
            
        Returns:
            True if valid
        """
        import re
        # Permission keys should be lowercase with dots
        # e.g., "capex.create", "workflow.execute", "admin.*"
        pattern = r'^[a-z]+(\.[a-z]+|\.\*)*$'
        return bool(re.match(pattern, key))
    
    def clear_cache(self):
        """Clear the permission cache."""
        self._permission_cache.clear()
        logger.debug("Permission cache cleared")