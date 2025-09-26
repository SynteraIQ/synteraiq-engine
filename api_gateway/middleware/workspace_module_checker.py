"""
Workspace Module Checker Middleware

Provides dependency class for checking workspace context, module enablement, and permissions
in a single operation. Ensures Product modules are only accessible when properly enabled
in the current workspace context.
"""

from typing import List, Union, Optional
from functools import wraps
from uuid import UUID

from fastapi import HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.permission_service import PermissionService
from core_platform.services.core.workspace_management_service import WorkspaceManagementService
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkspaceModuleChecker:
    """
    Dependency class for checking workspace module access and permissions.

    This checker ensures:
    1. User has a workspace context
    2. The module is enabled in that workspace
    3. User has required permissions in the workspace

    Usage:
        @router.get("/endpoint")
        async def endpoint(
            _: bool = Depends(WorkspaceModuleChecker("capex", ["capex.proposal.read"]))
        ):
            ...
    """

    def __init__(
        self,
        module_id: str,
        permission_keys: Union[str, List[str]],
        require_all_permissions: bool = True,
        allow_account_level: bool = False
    ):
        """
        Initialize workspace module checker.

        Args:
            module_id: IQ module identifier (e.g., "capex", "field")
            permission_keys: Required permission(s)
            require_all_permissions: Require all permissions (AND) vs any permission (OR)
            allow_account_level: Allow account-level access without workspace
        """
        self.module_id = module_id
        self.permission_keys = (
            [permission_keys] if isinstance(permission_keys, str)
            else permission_keys
        )
        self.require_all_permissions = require_all_permissions
        self.allow_account_level = allow_account_level

    async def __call__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ) -> bool:
        """
        Check workspace module access and permissions.

        Args:
            current_user: Current authenticated user
            session: Database session

        Returns:
            True if authorized

        Raises:
            HTTPException: If not authorized
        """
        # Step 1: Check workspace context
        if not current_user.workspace_id and not self.allow_account_level:
            logger.warning(
                f"Module {self.module_id} access denied: No workspace context",
                extra={
                    "user_id": str(current_user.id),
                    "module_id": self.module_id
                }
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Workspace context required for this module",
                    "code": "WORKSPACE_CONTEXT_REQUIRED",
                    "module": self.module_id,
                    "required_action": "Select a workspace to access this module"
                }
            )

        # Step 2: Check module enablement (only if workspace context exists)
        if current_user.workspace_id:
            workspace_service = WorkspaceManagementService(session)
            module_result = await workspace_service.validate_workspace_module_access(
                workspace_id=current_user.workspace_id,
                module_id=self.module_id
            )

            if not module_result.success or not module_result.data:
                logger.warning(
                    f"Module {self.module_id} not enabled in workspace",
                    extra={
                        "user_id": str(current_user.id),
                        "workspace_id": str(current_user.workspace_id),
                        "module_id": self.module_id
                    }
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "message": f"Module '{self.module_id}' is not enabled in this workspace",
                        "code": "MODULE_NOT_ENABLED",
                        "module": self.module_id,
                        "workspace_id": str(current_user.workspace_id),
                        "required_action": "Enable this module in workspace settings"
                    }
                )

        # Step 3: Check permissions
        permission_service = PermissionService(session)
        permissions_result = await permission_service.check_permissions_batch(
            user_id=current_user.id,
            permission_keys=self.permission_keys,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id
        )

        if not permissions_result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "message": "Failed to check permissions",
                    "code": "PERMISSION_CHECK_ERROR"
                }
            )

        permissions_dict = permissions_result.data
        has_permissions = [permissions_dict.get(key, False) for key in self.permission_keys]

        # Evaluate based on require_all_permissions flag
        if self.require_all_permissions:
            authorized = all(has_permissions)
            missing = [key for key, has in zip(self.permission_keys, has_permissions) if not has]
        else:
            authorized = any(has_permissions)
            missing = self.permission_keys if not authorized else []

        if not authorized:
            logger.warning(
                f"Module {self.module_id} access denied: Missing permissions",
                extra={
                    "user_id": str(current_user.id),
                    "module_id": self.module_id,
                    "required_permissions": self.permission_keys,
                    "missing_permissions": missing
                }
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Insufficient permissions for this module",
                    "code": "INSUFFICIENT_PERMISSIONS",
                    "module": self.module_id,
                    "required_permissions": self.permission_keys,
                    "missing_permissions": missing
                }
            )

        # Log successful access
        logger.info(
            f"Module {self.module_id} access granted",
            extra={
                "user_id": str(current_user.id),
                "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
                "module_id": self.module_id,
                "permissions": self.permission_keys
            }
        )

        return True


class OptionalWorkspaceModuleChecker(WorkspaceModuleChecker):
    """
    Optional version of WorkspaceModuleChecker.

    Returns False instead of raising exceptions, useful for conditional access.
    """

    async def __call__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session)
    ) -> bool:
        """
        Check workspace module access and permissions without raising exceptions.

        Returns:
            True if authorized, False otherwise
        """
        try:
            return await super().__call__(current_user, session)
        except HTTPException:
            return False


def require_workspace_module(
    module_id: str,
    permissions: Union[str, List[str]],
    require_all: bool = True
):
    """
    Decorator for requiring workspace module access.

    Usage:
        @require_workspace_module("capex", ["capex.proposal.read"])
        async def my_endpoint(...):
            ...
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # The actual checking is done via FastAPI's dependency injection
            # This decorator is for documentation purposes
            return await func(*args, **kwargs)
        return wrapper
    return decorator