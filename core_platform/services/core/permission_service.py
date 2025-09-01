"""
Permission Service - Focused on permission checking and resolution

Handles permission evaluation, caching, and wildcard matching.
Part of the distributed authorization framework.
"""

from typing import Optional, List, Set, Dict, Any
from uuid import UUID
from datetime import datetime, timedelta
import fnmatch

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories import UserRoleRepository, PermissionRepository
from core_platform.entities.core.rbac import Permission
from core_platform.utils.logging import get_logger, log_timing
from core_platform.exceptions.business import ValidationException

logger = get_logger(__name__)


class PermissionService(BaseService):
    """
    Service for permission checking and resolution.
    
    Responsibilities:
    - Check if user has specific permissions
    - Resolve permission wildcards
    - Cache permission checks
    - Get user's effective permissions
    """
    
    # Cache TTL in seconds
    CACHE_TTL = 300  # 5 minutes
    
    # Critical permissions that require extra validation
    CRITICAL_PERMISSIONS = [
        "system.*",
        "*.admin",
        "*.delete",
        "account.delete",
        "user.delete",
        "role.delete"
    ]
    
    def __init__(self, session: AsyncSession):
        """Initialize permission service."""
        super().__init__(session)
        self._cache: Dict[str, tuple[bool, datetime]] = {}
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "PermissionService"
    
    # ---------- Core Permission Checking ----------
    
    # Removed log_timing decorator
    async def check_permission(
        self,
        user_id: UUID,
        permission_key: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        use_cache: bool = True
    ) -> ServiceResult[bool]:
        """
        Check if user has a specific permission.
        
        Args:
            user_id: User to check
            permission_key: Permission key to check
            account_id: Account context
            workspace_id: Workspace context
            use_cache: Whether to use cache
            
        Returns:
            ServiceResult with boolean indicating if user has permission
        """
        try:
            # Check cache first
            if use_cache:
                cache_key = f"{user_id}:{permission_key}:{account_id}:{workspace_id}"
                cached = self._get_cached_result(cache_key)
                if cached is not None:
                    return ServiceResult.success_result(
                        message="Permission check (cached)",
                        data=cached,
                        metadata={"cached": True, "permission": permission_key}
                    )
            
            # Get user's permissions
            user_permissions = await self._get_user_permission_keys(
                user_id, account_id, workspace_id
            )
            
            # Check for exact match or wildcard match
            has_permission = self._match_permission(permission_key, user_permissions)
            
            # Cache the result
            if use_cache:
                self._cache_result(cache_key, has_permission)
            
            # Log critical permission checks
            if self._is_critical_permission(permission_key):
                logger.warning(
                    f"Critical permission check: {permission_key}",
                    extra={
                        "user_id": str(user_id),
                        "permission": permission_key,
                        "granted": has_permission,
                        "context": f"account:{account_id}, workspace:{workspace_id}"
                    }
                )
            
            return ServiceResult.success_result(
                message=f"Permission {'granted' if has_permission else 'denied'}",
                data=has_permission,
                metadata={
                    "permission": permission_key,
                    "user_id": str(user_id),
                    "granted": has_permission
                }
            )
            
        except Exception as e:
            logger.error(f"Error checking permission: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to check permission",
                errors=[str(e)],
                metadata={"permission": permission_key}
            )
    
    async def check_permissions_batch(
        self,
        user_id: UUID,
        permission_keys: List[str],
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, bool]]:
        """
        Check multiple permissions in batch.
        
        Args:
            user_id: User to check
            permission_keys: List of permissions to check
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            ServiceResult with dict of permission -> has_permission
        """
        try:
            # Get user's permissions once
            user_permissions = await self._get_user_permission_keys(
                user_id, account_id, workspace_id
            )
            
            # Check each permission
            results = {}
            for permission_key in permission_keys:
                results[permission_key] = self._match_permission(
                    permission_key, user_permissions
                )
            
            return ServiceResult.success_result(
                message=f"Checked {len(permission_keys)} permissions",
                data=results,
                metadata={
                    "user_id": str(user_id),
                    "permissions_checked": len(permission_keys),
                    "granted_count": sum(1 for v in results.values() if v)
                }
            )
            
        except Exception as e:
            logger.error(f"Error checking permissions batch: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to check permissions",
                errors=[str(e)]
            )
    
    async def get_user_permissions(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[List[str]]:
        """
        Get all effective permissions for a user.
        
        Args:
            user_id: User ID
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            ServiceResult with list of permission keys
        """
        try:
            permissions = await self._get_user_permission_keys(
                user_id, account_id, workspace_id
            )
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(permissions)} permissions",
                data=list(permissions),
                metadata={
                    "user_id": str(user_id),
                    "permission_count": len(permissions)
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting user permissions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get user permissions",
                errors=[str(e)]
            )
    
    # ---------- Permission Resolution ----------
    
    async def _get_user_permission_keys(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> Set[str]:
        """
        Get all permission keys for a user.
        
        Args:
            user_id: User ID
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            Set of permission keys
        """
        user_role_repo = UserRoleRepository(self.session)
        
        # Get permissions from user's roles
        permissions = await user_role_repo.get_user_permissions(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        # Extract permission keys
        permission_keys = {p.key for p in permissions}
        
        # Add wildcard expansions
        expanded_keys = set()
        for key in permission_keys:
            expanded_keys.add(key)
            # Add parent wildcards (e.g., "proposal.read" -> "proposal.*", "*")
            parts = key.split('.')
            for i in range(len(parts)):
                wildcard = '.'.join(parts[:i]) + '.*' if i > 0 else '*'
                if wildcard in permission_keys:
                    expanded_keys.add(key)
        
        return permission_keys
    
    def _match_permission(
        self,
        requested: str,
        available: Set[str]
    ) -> bool:
        """
        Check if requested permission matches available permissions.
        
        Handles wildcards:
        - "*" matches everything
        - "resource.*" matches "resource.read", "resource.write", etc.
        
        Args:
            requested: Requested permission
            available: Available permissions
            
        Returns:
            True if permission matches
        """
        # Direct match
        if requested in available:
            return True
        
        # Check wildcards in available permissions
        for perm in available:
            if '*' in perm:
                # Use fnmatch for wildcard matching
                if fnmatch.fnmatch(requested, perm):
                    return True
                
                # Also check hierarchical wildcards
                if perm.endswith('.*'):
                    prefix = perm[:-2]
                    if requested.startswith(prefix + '.'):
                        return True
            
            # Check if available permission is more specific than requested
            # e.g., has "proposal.admin" when checking "proposal.read"
            if perm.endswith('.admin'):
                resource = perm[:-6]  # Remove ".admin"
                if requested.startswith(resource + '.'):
                    return True
        
        # Global admin check
        if 'system.admin' in available or '*.admin' in available:
            return True
        
        return False
    
    def _is_critical_permission(self, permission_key: str) -> bool:
        """
        Check if permission is critical and needs extra logging.
        
        Args:
            permission_key: Permission to check
            
        Returns:
            True if critical permission
        """
        for critical in self.CRITICAL_PERMISSIONS:
            if fnmatch.fnmatch(permission_key, critical):
                return True
        return False
    
    # ---------- Caching ----------
    
    def _get_cached_result(self, cache_key: str) -> Optional[bool]:
        """
        Get cached permission result.
        
        Args:
            cache_key: Cache key
            
        Returns:
            Cached result or None
        """
        if cache_key in self._cache:
            result, timestamp = self._cache[cache_key]
            if datetime.utcnow() - timestamp < timedelta(seconds=self.CACHE_TTL):
                return result
            else:
                # Remove expired entry
                del self._cache[cache_key]
        return None
    
    def _cache_result(self, cache_key: str, result: bool):
        """
        Cache permission result.
        
        Args:
            cache_key: Cache key
            result: Result to cache
        """
        self._cache[cache_key] = (result, datetime.utcnow())
        
        # Clean old entries if cache is too large
        if len(self._cache) > 1000:
            self._clean_cache()
    
    def _clean_cache(self):
        """Remove expired cache entries."""
        now = datetime.utcnow()
        expired = [
            key for key, (_, timestamp) in self._cache.items()
            if now - timestamp >= timedelta(seconds=self.CACHE_TTL)
        ]
        for key in expired:
            del self._cache[key]
    
    def clear_cache(self, user_id: Optional[UUID] = None):
        """
        Clear permission cache.
        
        Args:
            user_id: Clear only for specific user, or all if None
        """
        if user_id:
            # Clear entries for specific user
            user_str = str(user_id)
            keys_to_remove = [
                key for key in self._cache.keys()
                if key.startswith(user_str + ":")
            ]
            for key in keys_to_remove:
                del self._cache[key]
        else:
            # Clear all
            self._cache.clear()
    
    # ---------- Validation ----------
    
    async def validate_permission_key(
        self,
        permission_key: str
    ) -> ServiceResult[bool]:
        """
        Validate if permission key exists and is valid.
        
        Args:
            permission_key: Permission key to validate
            
        Returns:
            ServiceResult with validation status
        """
        try:
            # Check format
            if not permission_key or not isinstance(permission_key, str):
                return ServiceResult.error_result(
                    message="Invalid permission key format",
                    errors=["Permission key must be a non-empty string"]
                )
            
            # Check structure (resource.action)
            parts = permission_key.split('.')
            if len(parts) < 2 and permission_key != '*':
                return ServiceResult.error_result(
                    message="Invalid permission key structure",
                    errors=["Permission key should be in format: resource.action"]
                )
            
            # Check if exists in database (excluding wildcards)
            if '*' not in permission_key:
                perm_repo = PermissionRepository(self.session)
                exists = await perm_repo.get_by_key(permission_key)
                
                if not exists:
                    return ServiceResult.warning_result(
                        message="Permission key not found in system",
                        data=False,
                        warnings=[f"Permission '{permission_key}' is not defined"]
                    )
            
            return ServiceResult.success_result(
                message="Permission key is valid",
                data=True,
                metadata={"permission_key": permission_key}
            )
            
        except Exception as e:
            logger.error(f"Error validating permission key: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to validate permission key",
                errors=[str(e)]
            )

    async def get_user_permissions_data(self, user_id: UUID, filters: Optional[Dict[str, Any]] = None) -> ServiceResult[Dict[str, Any]]:
        """
        Get user permissions using clean architecture patterns.
        
        Args:
            user_id: User UUID
            filters: Optional filters (account_id, workspace_id, include_inherited)
            
        Returns:
            ServiceResult with user permissions data
        """
        logger.info(
            f"Getting user permissions: {user_id}",
            extra={
                'user_id': str(user_id),
                'filters': filters,
                'operation': 'get_user_permissions'
            }
        )
        
        try:
            filters = filters or {}
            permissions = await self.get_user_permissions(
                user_id=user_id,
                account_id=filters.get('account_id'),
                workspace_id=filters.get('workspace_id'),
                include_inherited=filters.get('include_inherited', True)
            )
            
            permissions_data = []
            for perm in permissions:
                permissions_data.append({
                    "id": str(perm.id),
                    "key": perm.key,
                    "description": perm.description
                })
            
            return ServiceResult.success_result(
                message="User permissions retrieved successfully",
                data={
                    "permissions": permissions_data,
                    "total": len(permissions_data)
                },
                metadata={"user_id": str(user_id)}
            )
            
        except Exception as e:
            logger.error(f"Error getting user permissions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get user permissions",
                errors=["SYSTEM_ERROR"],
                metadata={"user_id": str(user_id)}
            )