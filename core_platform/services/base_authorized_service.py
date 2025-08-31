"""
Base Authorized Service with RBAC Integration

Provides a base service class with built-in authorization hooks
for consistent permission checking across all services.
"""

from typing import Optional, Dict, Any, List, Tuple, Set
from uuid import UUID
from abc import ABC, abstractmethod
from functools import wraps
import asyncio
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.auth.permission_service import PermissionService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import (
    ValidationException,
    UnauthorizedException,
    ForbiddenException
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AuthorizationContext:
    """Context for authorization checks."""
    
    def __init__(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[UUID] = None,
        action: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.user_id = user_id
        self.account_id = account_id
        self.workspace_id = workspace_id
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.action = action
        self.metadata = metadata or {}
        self._cached_permissions: Optional[Set[str]] = None
    
    def __str__(self):
        return (
            f"AuthContext(user={self.user_id}, "
            f"account={self.account_id}, "
            f"workspace={self.workspace_id}, "
            f"resource={self.resource_type}:{self.resource_id}, "
            f"action={self.action})"
        )


class BaseAuthorizedService(BaseService, ABC):
    """
    Base service class with built-in RBAC authorization.
    
    Features:
    1. Pre-call authorization hooks
    2. Post-call audit hooks
    3. Resource-level permission checking
    4. Cached permission evaluation
    5. Flexible authorization policies
    """
    
    # Override in subclasses to define service-specific permissions
    PERMISSION_MAP: Dict[str, List[str]] = {}
    
    # Resource type for this service (e.g., 'proposal', 'workflow')
    RESOURCE_TYPE: str = ""
    
    # Whether to enforce authorization by default
    ENFORCE_AUTHORIZATION: bool = True
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        bypass_authorization: bool = False
    ):
        """
        Initialize authorized service.
        
        Args:
            session: Database session
            current_user_id: Current authenticated user
            request_id: Request ID for tracing
            bypass_authorization: Skip authorization checks (for system operations)
        """
        super().__init__(session)
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.bypass_authorization = bypass_authorization
        
        # Initialize permission service
        self.permission_service = PermissionService(session)
        
        # Cache for permission checks within this request
        self._permission_cache: Dict[str, bool] = {}
    
    # ---------- Authorization Hooks ----------
    
    async def pre_call_authorization(
        self,
        method_name: str,
        auth_context: AuthorizationContext,
        **kwargs
    ) -> ServiceResult[bool]:
        """
        Pre-call authorization hook.
        
        Called before every service method to check permissions.
        
        Args:
            method_name: Method being called
            auth_context: Authorization context
            **kwargs: Method arguments
            
        Returns:
            ServiceResult with authorization status
        """
        # Skip if authorization is bypassed
        if self.bypass_authorization or not self.ENFORCE_AUTHORIZATION:
            return ServiceResult.success_result(
                message="Authorization bypassed",
                data=True,
                metadata={"bypassed": True}
            )
        
        # Check if user is authenticated
        if not auth_context.user_id:
            return ServiceResult.error_result(
                message="User not authenticated",
                errors=["Authentication required"],
                metadata={"method": method_name}
            )
        
        # Get required permissions for this method
        required_permissions = self.get_required_permissions(method_name, auth_context)
        
        if not required_permissions:
            # No specific permissions required
            return ServiceResult.success_result(
                message="No permissions required",
                data=True,
                metadata={"method": method_name}
            )
        
        # Check each required permission
        for permission in required_permissions:
            cache_key = f"{auth_context.user_id}:{permission}:{auth_context.account_id}:{auth_context.workspace_id}"
            
            # Check cache first
            if cache_key in self._permission_cache:
                has_permission = self._permission_cache[cache_key]
            else:
                # Check with permission service
                permission_result = await self.permission_service.check_permission(
                    user_id=auth_context.user_id,
                    permission_key=permission,
                    account_id=auth_context.account_id,
                    workspace_id=auth_context.workspace_id
                )
                has_permission = permission_result.data if permission_result.success else False
                self._permission_cache[cache_key] = has_permission
            
            if not has_permission:
                logger.warning(
                    f"Permission denied for {method_name}",
                    extra={
                        "user_id": str(auth_context.user_id),
                        "permission": permission,
                        "method": method_name,
                        "resource": f"{auth_context.resource_type}:{auth_context.resource_id}"
                    }
                )
                
                return ServiceResult.error_result(
                    message=f"Permission denied: {permission}",
                    errors=[f"User lacks required permission: {permission}"],
                    metadata={
                        "method": method_name,
                        "required_permission": permission,
                        "user_id": str(auth_context.user_id)
                    }
                )
        
        # Check resource-level permissions if applicable
        if auth_context.resource_id:
            resource_check = await self.check_resource_permission(auth_context)
            if not resource_check.success:
                return resource_check
        
        logger.debug(
            f"Authorization successful for {method_name}",
            extra={
                "user_id": str(auth_context.user_id),
                "method": method_name,
                "permissions": required_permissions
            }
        )
        
        return ServiceResult.success_result(
            message="Authorization successful",
            data=True,
            metadata={
                "method": method_name,
                "permissions_checked": required_permissions
            }
        )
    
    async def post_call_audit(
        self,
        method_name: str,
        auth_context: AuthorizationContext,
        result: Any,
        **kwargs
    ):
        """
        Post-call audit hook.
        
        Called after service method execution for audit logging.
        
        Args:
            method_name: Method that was called
            auth_context: Authorization context
            result: Method result
            **kwargs: Method arguments
        """
        # Audit critical operations
        if self.is_critical_operation(method_name):
            logger.info(
                f"Critical operation performed: {method_name}",
                extra={
                    "user_id": str(auth_context.user_id),
                    "method": method_name,
                    "resource": f"{auth_context.resource_type}:{auth_context.resource_id}",
                    "action": auth_context.action,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
    
    # ---------- Permission Resolution ----------
    
    def get_required_permissions(
        self,
        method_name: str,
        auth_context: AuthorizationContext
    ) -> List[str]:
        """
        Get required permissions for a method.
        
        Override in subclasses for custom permission logic.
        
        Args:
            method_name: Method name
            auth_context: Authorization context
            
        Returns:
            List of required permission keys
        """
        # Check permission map
        if method_name in self.PERMISSION_MAP:
            return self.PERMISSION_MAP[method_name]
        
        # Default permission based on method prefix
        if method_name.startswith("create_"):
            return [f"{self.RESOURCE_TYPE}.create"]
        elif method_name.startswith("update_"):
            return [f"{self.RESOURCE_TYPE}.update"]
        elif method_name.startswith("delete_"):
            return [f"{self.RESOURCE_TYPE}.delete"]
        elif method_name.startswith(("get_", "list_", "find_")):
            return [f"{self.RESOURCE_TYPE}.read"]
        elif method_name.startswith("approve_"):
            return [f"{self.RESOURCE_TYPE}.approve"]
        
        # No specific permission required
        return []
    
    async def check_resource_permission(
        self,
        auth_context: AuthorizationContext
    ) -> ServiceResult[bool]:
        """
        Check resource-level permissions.
        
        Override in subclasses for resource-specific checks.
        
        Args:
            auth_context: Authorization context
            
        Returns:
            ServiceResult with permission status
        """
        # Default implementation - no resource-level checks
        return ServiceResult.success_result(
            message="Resource permission check passed",
            data=True
        )
    
    def is_critical_operation(self, method_name: str) -> bool:
        """
        Check if an operation is critical and needs extra audit.
        
        Args:
            method_name: Method name
            
        Returns:
            True if critical operation
        """
        critical_prefixes = ["delete_", "approve_", "reject_", "archive_"]
        return any(method_name.startswith(prefix) for prefix in critical_prefixes)
    
    # ---------- Authorized Method Wrapper ----------
    
    def authorized_method(self, permission_keys: Optional[List[str]] = None):
        """
        Decorator for authorized methods.
        
        Usage:
            @authorized_method(["proposal.update"])
            async def update_proposal(self, ...):
                ...
        
        Args:
            permission_keys: Required permissions (overrides defaults)
        """
        def decorator(func):
            @wraps(func)
            async def wrapper(self, *args, **kwargs):
                # Extract or create authorization context
                auth_context = kwargs.pop("auth_context", None)
                if not auth_context:
                    auth_context = AuthorizationContext(
                        user_id=self.current_user_id,
                        action=func.__name__
                    )
                
                # Override permissions if specified
                if permission_keys:
                    original_map = self.PERMISSION_MAP.get(func.__name__, [])
                    self.PERMISSION_MAP[func.__name__] = permission_keys
                
                try:
                    # Pre-call authorization
                    auth_result = await self.pre_call_authorization(
                        func.__name__,
                        auth_context,
                        **kwargs
                    )
                    
                    if not auth_result.success:
                        return auth_result
                    
                    # Execute the method
                    result = await func(self, *args, **kwargs)
                    
                    # Post-call audit
                    await self.post_call_audit(
                        func.__name__,
                        auth_context,
                        result,
                        **kwargs
                    )
                    
                    return result
                    
                finally:
                    # Restore original permissions
                    if permission_keys and func.__name__ in self.PERMISSION_MAP:
                        if original_map:
                            self.PERMISSION_MAP[func.__name__] = original_map
                        else:
                            del self.PERMISSION_MAP[func.__name__]
            
            return wrapper
        return decorator
    
    # ---------- Batch Authorization ----------
    
    async def check_permissions_batch(
        self,
        user_id: UUID,
        permission_keys: List[str],
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, bool]:
        """
        Check multiple permissions in batch.
        
        Args:
            user_id: User ID
            permission_keys: List of permissions to check
            account_id: Account context
            workspace_id: Workspace context
            
        Returns:
            Dictionary of permission -> has_permission
        """
        results = {}
        
        # Check permissions in parallel
        tasks = []
        for permission in permission_keys:
            task = self.rbac_service.check_permission(
                user_id=user_id,
                permission_key=permission,
                account_id=account_id,
                workspace_id=workspace_id
            )
            tasks.append((permission, task))
        
        # Gather results
        for permission, task in tasks:
            try:
                results[permission] = await task
            except Exception as e:
                logger.error(f"Error checking permission {permission}: {e}")
                results[permission] = False
        
        return results
    
    # ---------- Helper Methods ----------
    
    async def get_user_permissions(
        self,
        user_id: Optional[UUID] = None
    ) -> Set[str]:
        """
        Get all permissions for current or specified user.
        
        Args:
            user_id: User ID (defaults to current user)
            
        Returns:
            Set of permission keys
        """
        user_id = user_id or self.current_user_id
        if not user_id:
            return set()
        
        permissions_result = await self.permission_service.get_user_permissions(
            user_id=user_id,
            account_id=None,  # Get all permissions
            workspace_id=None
        )
        permissions = permissions_result.data if permissions_result.success else []
        
        return set(permissions)
    
    async def require_permission(
        self,
        permission_key: str,
        user_id: Optional[UUID] = None
    ):
        """
        Require a specific permission or raise exception.
        
        Args:
            permission_key: Required permission
            user_id: User ID (defaults to current user)
            
        Raises:
            ForbiddenException: If permission not granted
        """
        user_id = user_id or self.current_user_id
        if not user_id:
            raise UnauthorizedException("User not authenticated")
        
        permission_result = await self.permission_service.check_permission(
            user_id=user_id,
            permission_key=permission_key
        )
        has_permission = permission_result.data if permission_result.success else False
        
        if not has_permission:
            raise ForbiddenException(f"Permission denied: {permission_key}")