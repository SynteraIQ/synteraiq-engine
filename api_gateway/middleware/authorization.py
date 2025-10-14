"""
Authorization Middleware and Decorators for FastAPI

Provides decorators and middleware for consistent authorization
across all API endpoints.

Default Permissions:
- All authenticated users get basic read permissions by default
- Write operations require explicit role-based permissions
- Security comes from workspace/product scoping, not account-level read restrictions
"""

from typing import Any, Callable, List, Optional, Type, Union
from functools import wraps
import asyncio
from uuid import UUID

from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.permission_service import PermissionService
from core_platform.services.core.role_service import RoleService
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.configuration.default_permissions import is_default_permission
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class PermissionChecker:
    """
    Dependency class for permission checking.

    Usage:
        @router.get("/endpoint")
        async def endpoint(
            has_permission: bool = Depends(PermissionChecker("resource.read"))
        ):
            ...
    """

    def __init__(
        self,
        permission_keys: Union[str, List[str]],
        require_all: bool = True,
        check_resource_owner: bool = False
    ):
        """
        Initialize permission checker.

        Args:
            permission_keys: Required permission(s)
            require_all: Require all permissions (AND) vs any permission (OR)
            check_resource_owner: Also allow resource owner access
        """
        self.permission_keys = (
            [permission_keys] if isinstance(permission_keys, str)
            else permission_keys
        )
        self.require_all = require_all
        self.check_resource_owner = check_resource_owner

    async def __call__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ) -> bool:
        """
        Check permissions for current user.

        Default Permissions:
        - All authenticated users automatically have default read permissions
        - No need to check roles for default permissions
        - Only check roles for elevated/restricted permissions

        Args:
            current_user: Current authenticated user
            session: Database session

        Returns:
            True if authorized

        Raises:
            HTTPException: If not authorized
        """
        # Fast path: Check if all required permissions are default permissions
        # If so, grant access immediately without database query
        all_default = all(is_default_permission(key) for key in self.permission_keys)

        if all_default:
            logger.debug(
                f"User {current_user.id} granted default permissions: {self.permission_keys}"
            )
            return True

        # Some permissions are not default - need to check user's roles
        permission_service = PermissionService(session)

        # Check permissions in batch
        # Use the current user's workspace context for workspace-aware permissions
        permissions_result = await permission_service.check_permissions_batch(
            user_id=current_user.id,
            permission_keys=self.permission_keys,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id  # Pass user's current workspace
        )

        if not permissions_result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to check permissions"
            )

        permissions_dict = permissions_result.data

        # For each permission, check if it's default OR user has it through roles
        has_permissions = [
            is_default_permission(key) or permissions_dict.get(key, False)
            for key in self.permission_keys
        ]

        # Evaluate based on require_all flag
        if self.require_all:
            authorized = all(has_permissions)
            missing_perms = [
                perm for perm, has in zip(self.permission_keys, has_permissions)
                if not has
            ]
        else:
            authorized = any(has_permissions)
            missing_perms = self.permission_keys if not authorized else []

        if not authorized:
            logger.warning(
                f"Permission denied for user {current_user.email}",
                extra={
                    "user_id": str(current_user.id),
                    "required_permissions": self.permission_keys,
                    "missing_permissions": missing_perms
                }
            )

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Insufficient permissions",
                    "code": "PERMISSION_DENIED",
                    "required_permissions": self.permission_keys,
                    "missing_permissions": missing_perms
                }
            )

        return True


def require_permission(
    permission_keys: Union[str, List[str]],
    require_all: bool = True
):
    """
    Decorator for requiring permissions on endpoints.

    Usage:
        @router.get("/endpoint")
        @require_permission("resource.read")
        async def endpoint(...):
            ...

    Args:
        permission_keys: Required permission(s)
        require_all: Require all permissions vs any permission
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Extract dependencies from kwargs
            current_user = None
            session = None

            for key, value in kwargs.items():
                if isinstance(value, CurrentUser):
                    current_user = value
                elif isinstance(value, AsyncSession):
                    session = value

            if not current_user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required"
                )

            if not session:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Database session required"
                )

            # Check permissions
            checker = PermissionChecker(permission_keys, require_all)
            await checker(current_user, session)

            # Call the original function
            return await func(*args, **kwargs)

        return wrapper
    return decorator


def require_any_permission(*permission_keys: str):
    """
    Decorator requiring any of the specified permissions.

    Usage:
        @router.get("/endpoint")
        @require_any_permission("resource.read", "resource.admin")
        async def endpoint(...):
            ...
    """
    return require_permission(list(permission_keys), require_all=False)


def require_all_permissions(*permission_keys: str):
    """
    Decorator requiring all of the specified permissions.

    Usage:
        @router.get("/endpoint")
        @require_all_permissions("resource.read", "resource.export")
        async def endpoint(...):
            ...
    """
    return require_permission(list(permission_keys), require_all=True)


class ResourceOwnerChecker:
    """
    Check if user owns a resource or has override permission.

    Usage:
        @router.get("/resource/{resource_id}")
        async def get_resource(
            resource_id: UUID,
            authorized: bool = Depends(
                ResourceOwnerChecker("resource", "resource.admin")
            )
        ):
            ...
    """

    def __init__(
        self,
        resource_type: str,
        override_permission: Optional[str] = None,
        owner_field: str = "created_by"
    ):
        """
        Initialize resource owner checker.

        Args:
            resource_type: Type[Any]of resource (for logging)
            override_permission: Permission that overrides ownership check
            owner_field: Field name for owner ID
        """
        self.resource_type = resource_type
        self.override_permission = override_permission
        self.owner_field = owner_field

    async def __call__(
        self,
        resource_id: UUID,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ) -> bool:
        """
        Check if user owns resource or has override permission.

        Args:
            resource_id: Resource ID
            current_user: Current user
            session: Database session

        Returns:
            True if authorized

        Raises:
            HTTPException: If not authorized
        """
        # Check override permission first
        if self.override_permission:
            permission_service = PermissionService(session)

            override_result = await permission_service.check_permission(
                user_id=current_user.id,
                permission_key=self.override_permission,
                account_id=current_user.account_id,
                workspace_id=current_user.workspace_id  # Include workspace context
            )

            if override_result.success and override_result.data:
                return True

        # Check resource ownership
        # This would need to be implemented based on resource type
        # For now, return the override check result

        logger.warning(
            f"Access denied to {self.resource_type} {resource_id}",
            extra={
                "user_id": str(current_user.id),
                "resource_type": self.resource_type,
                "resource_id": str(resource_id)
            }
        )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "You don't have access to this resource",
                "code": "RESOURCE_ACCESS_DENIED",
                "resource_type": self.resource_type,
                "resource_id": str(resource_id)
            }
        )


class RoleChecker:
    """
    Check if user has specific role(s).

    Usage:
        @router.get("/admin-endpoint")
        async def admin_endpoint(
            has_role: bool = Depends(RoleChecker(["admin", "super_admin"]))
        ):
            ...
    """

    def __init__(
        self,
        role_slugs: Union[str, List[str]],
        require_all: bool = False
    ):
        """
        Initialize role checker.

        Args:
            role_slugs: Required role slug(s)
            require_all: Require all roles vs any role
        """
        self.role_slugs = (
            [role_slugs] if isinstance(role_slugs, str)
            else role_slugs
        )
        self.require_all = require_all

    async def __call__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ) -> bool:
        """
        Check if user has required role(s).

        Args:
            current_user: Current user
            session: Database session

        Returns:
            True if has required role(s)

        Raises:
            HTTPException: If doesn't have required role(s)
        """
        role_service = RoleService(session)

        # Get user roles
        roles_result = await role_service.get_user_roles_data(
            user_id=current_user.id
        )

        if not roles_result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to check user roles"
            )

        user_roles = roles_result.data.get("roles", [])
        user_role_slugs = {role["slug"] for role in user_roles}

        # Check required roles
        has_roles = [
            role_slug in user_role_slugs
            for role_slug in self.role_slugs
        ]

        if self.require_all:
            authorized = all(has_roles)
            missing_roles = [
                role for role, has in zip(self.role_slugs, has_roles)
                if not has
            ]
        else:
            authorized = any(has_roles)
            missing_roles = self.role_slugs if not authorized else []

        if not authorized:
            logger.warning(
                f"Role check failed for user {current_user.email}",
                extra={
                    "user_id": str(current_user.id),
                    "required_roles": self.role_slugs,
                    "user_roles": list(user_role_slugs),
                    "missing_roles": missing_roles
                }
            )

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Required role(s) not found",
                    "code": "ROLE_REQUIRED",
                    "required_roles": self.role_slugs,
                    "missing_roles": missing_roles
                }
            )

        return True


# Convenience dependencies
RequireAdmin = RoleChecker(["admin", "super_admin"])
RequireManager = RoleChecker(["manager", "admin", "super_admin"])
RequireApprover = PermissionChecker("capex.approval.approve")
RequireViewer = PermissionChecker("capex.proposal.read")


# Combined authorization checker
class AuthorizationChecker:
    """
    Combined authorization checker for complex requirements.

    Usage:
        @router.get("/complex-endpoint")
        async def complex_endpoint(
            authorized: bool = Depends(
                AuthorizationChecker(
                    permissions=["resource.read"],
                    roles=["manager"],
                    require_any=True  # Any permission OR any role
                )
            )
        ):
            ...
    """

    def __init__(
        self,
        permissions: Optional[List[str]] = None,
        roles: Optional[List[str]] = None,
        require_any: bool = False,
        custom_check: Optional[Callable] = None
    ):
        """
        Initialize combined authorization checker.

        Args:
            permissions: Required permissions
            roles: Required roles
            require_any: Any permission/role vs all
            custom_check: Custom authorization function
        """
        self.permissions = permissions or []
        self.roles = roles or []
        self.require_any = require_any
        self.custom_check = custom_check

    async def __call__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ) -> bool:
        """
        Perform combined authorization check.

        Args:
            current_user: Current user
            session: Database session

        Returns:
            True if authorized

        Raises:
            HTTPException: If not authorized
        """
        checks = []

        # Check permissions
        if self.permissions:
            try:
                perm_checker = PermissionChecker(
                    self.permissions,
                    require_all=not self.require_any
                )
                await perm_checker(current_user, session)
                checks.append(True)
            except HTTPException:
                checks.append(False)

        # Check roles
        if self.roles:
            try:
                role_checker = RoleChecker(
                    self.roles,
                    require_all=not self.require_any
                )
                await role_checker(current_user, session)
                checks.append(True)
            except HTTPException:
                checks.append(False)

        # Custom check
        if self.custom_check:
            try:
                result = await self.custom_check(current_user, session)
                checks.append(bool(result))
            except Exception:
                checks.append(False)

        # Evaluate results
        if not checks:
            return True  # No checks required

        authorized = any(checks) if self.require_any else all(checks)

        if not authorized:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Authorization failed",
                    "code": "AUTHORIZATION_FAILED",
                    "required_permissions": self.permissions,
                    "required_roles": self.roles
                }
            )

        return True
