"""
Permission Handler - Simplified permission checking

Provides clean, centralized permission checking with better error messages.
"""
# type: ignore

from typing import Any, List, Optional, Set
import logging

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session

logger = logging.getLogger(__name__)


class PermissionHandler:
    """
    Simplified permission checking with clear error messages.
    
    Usage:
        @router.post("/admin-action")
        async def admin_action(
            perms: PermissionHandler = Depends()
        ):
            # Check single permission
            await perms.require("admin.write")
            
            # Check any of multiple permissions
            await perms.require_any(["admin.write", "super.admin"])
            
            # Check all permissions
            await perms.require_all(["read", "write", "delete"])
            
            # Check conditionally
            if perms.has("admin.write"):
                # Do admin stuff
    """
    
    def __init__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ):
        self.user = current_user
        self.session = session
        self._permissions: Optional[Set[str]] = None
        self._roles: Optional[Set[str]] = None
    
    async def _load_permissions(self):
        """Lazy load user permissions."""
        if self._permissions is None:
            try:
                from core_platform.services.auth.permission_service import PermissionService
                
                service = PermissionService(self.session)
                result = await service.get_user_permissions_data(self.user.id)
                
                if result.success and result.data:
                    # Extract permission keys from the permission objects
                    permissions = result.data.get("permissions", [])
                    self._permissions = set(perm["key"] for perm in permissions)
                    # For now, we'll need to get roles separately
                    self._roles = set()
                else:
                    self._permissions = set()
                    self._roles = set()
                    
                logger.debug(f"Loaded permissions for user {self.user.email}: {self._permissions}")
                
            except Exception as e:
                logger.error(f"Failed to load permissions: {e}")
                self._permissions = set()
                self._roles = set()
    
    async def require(self, permission: str):
        """
        Require a single permission.
        
        Args:
            permission: Permission string (e.g., "proposal.create")
            
        Raises:
            HTTPException: 403 if permission not granted
        """
        await self._load_permissions()
        
        if permission not in self._permissions:
            logger.warning(
                f"Permission denied: User {self.user.email} lacks '{permission}'"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": f"You don't have permission to perform this action",
                    "required_permission": permission,
                    "code": "PERMISSION_DENIED"
                }
            )
    
    async def require_any(self, permissions: List[str]):
        """
        Require at least one of the specified permissions.
        
        Args:
            permissions: List of permission strings
            
        Raises:
            HTTPException: 403 if none of the permissions are granted
        """
        await self._load_permissions()
        
        if not any(p in self._permissions for p in permissions):
            logger.warning(
                f"Permission denied: User {self.user.email} lacks any of {permissions}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "You don't have permission to perform this action",
                    "required_any": permissions,
                    "code": "PERMISSION_DENIED"
                }
            )
    
    async def require_all(self, permissions: List[str]):
        """
        Require all specified permissions.
        
        Args:
            permissions: List of permission strings
            
        Raises:
            HTTPException: 403 if any permission is missing
        """
        await self._load_permissions()
        
        missing = [p for p in permissions if p not in self._permissions]
        
        if missing:
            logger.warning(
                f"Permission denied: User {self.user.email} missing {missing}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "You don't have all required permissions",
                    "missing_permissions": missing,
                    "code": "PERMISSIONS_MISSING"
                }
            )
    
    async def has(self, permission: str) -> bool:
        """
        Check if user has a permission without raising exception.
        
        Args:
            permission: Permission string to check
            
        Returns:
            True if user has permission, False otherwise
        """
        await self._load_permissions()
        return permission in self._permissions
    
    async def has_any(self, permissions: List[str]) -> bool:
        """Check if user has any of the specified permissions."""
        await self._load_permissions()
        return any(p in self._permissions for p in permissions)
    
    async def has_all(self, permissions: List[str]) -> bool:
        """Check if user has all specified permissions."""
        await self._load_permissions()
        return all(p in self._permissions for p in permissions)
    
    async def has_role(self, role: str) -> bool:
        """Check if user has a specific role."""
        await self._load_permissions()
        return role in self._roles
    
    async def get_permissions(self) -> Set[str]:
        """Get all user permissions."""
        await self._load_permissions()
        return self._permissions.copy()
    
    async def get_roles(self) -> Set[str]:
        """Get all user roles."""
        await self._load_permissions()
        return self._roles.copy()
    
    def require_admin(self):
        """
        Shortcut to require admin permissions.
        
        Raises:
            HTTPException: 403 if not admin
        """
        return self.require_any(["admin", "super.admin", "system.admin"])
    
    def require_workspace_admin(self):
        """
        Shortcut to require workspace admin permissions.
        
        Raises:
            HTTPException: 403 if not workspace admin
        """
        return self.require_any(["workspace.admin", "admin", "super.admin"])


# Convenience function for dependency injection
def get_permissions() -> PermissionHandler:
    """Get permission handler dependency."""
    return PermissionHandler()


# Shortcut dependencies for common permission checks
async def require_admin(perms: PermissionHandler = Depends(get_permissions)):
    """Dependency that requires admin permissions."""
    await perms.require_admin()
    return perms


async def require_workspace_admin(perms: PermissionHandler = Depends(get_permissions)):
    """Dependency that requires workspace admin permissions."""
    await perms.require_workspace_admin()
    return perms