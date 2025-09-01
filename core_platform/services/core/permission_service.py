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
from core_platform.repositories import PermissionRepository, RoleRepository
from core_platform.repositories import UserRoleRepository
from core_platform.exceptions import (
    ResourceNotFoundException,
    UnauthorizedException,
    ValidationException
)
from core_platform.utils.logging import get_logger, LogContext, log_timing
from ..base_service import BaseService
from ..audit_service import AuditService, AuditSeverity
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

# Enhanced logging imports
from core_platform.utils.service_logging import (
    create_service_logger,
    ServiceOperation,
    logged_service_method
)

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
        super().__init__(session, current_user_id, request_id)
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        
        # Initialize enhanced service logger
        self.service_logger = create_service_logger(
            service_name="PermissionService",
            service_type="security_rbac",
            version="1.0.0"
        )
        self.log_context = LogContext(
            service="PermissionService",
            request_id=request_id,
            user_id=str(current_user_id) if current_user_id else None
        )
        
        # Cache for permission checks (cleared on updates)
        self._permission_cache: Dict[str, bool] = {}
    
    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "PermissionService"
    
    # ========================================================================
    # Clean Architecture Methods with ServiceResult
    # ========================================================================
    
    @log_timing("check_permission_clean")
    @logged_service_method(
        operation=ServiceOperation.READ,
        entity_type="Permission",
        capture_input=True,
        performance_threshold_ms=1500
    )
    async def check(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Check permission using clean architecture patterns.
        
        Args:
            data: Permission check data (permission_key, user_id, account_id, workspace_id, raise_on_denied)
            
        Returns:
            ServiceResult with permission check result
        """
        logger.info(
            "Checking permission",
            extra={
                'permission_key': data.get('permission_key'),
                'user_id': data.get('user_id'),
                'operation': 'check_permission'
            }
        )
        
        try:
            if not data.get('permission_key'):
                raise ValidationException("Permission key is required")
            
            has_permission = await self.check_permission(
                permission_key=data['permission_key'],
                user_id=data.get('user_id') or self.current_user_id,
                account_id=data.get('account_id'),
                workspace_id=data.get('workspace_id'),
                raise_on_denied=data.get('raise_on_denied', False)
            )
            
            permission_data = {
                "has_permission": has_permission,
                "permission_key": data['permission_key'],
                "user_id": str(data.get('user_id') or self.current_user_id),
                "checked_at": datetime.now(timezone.utc).isoformat()
            }
            
            if has_permission:
                return ServiceResult.success_result(
                    message="Permission granted",
                    data=permission_data,
                    metadata={"permission_granted": True}
                )
            else:
                return ServiceResult.warning_result(
                    message="Permission denied",
                    data=permission_data,
                    warnings=["PERMISSION_DENIED"],
                    metadata={"permission_denied": True}
                )
            
        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except UnauthorizedException as e:
            logger.warning(f"Unauthorized: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["UNAUTHORIZED"],
                metadata={"authorization_error": True}
            )
        
        except Exception as e:
            logger.error(f"Error checking permission: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to check permission",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    @log_timing("create_permission_clean")
    async def create(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create permission using clean architecture patterns.
        
        Args:
            data: Permission data (key, name, description, category, metadata)
            
        Returns:
            ServiceResult with created permission data
        """
        logger.info(
            "Creating permission",
            extra={
                'permission_key': data.get('key'),
                'operation': 'create_permission'
            }
        )
        
        try:
            # Validate required fields
            if not data.get('key'):
                raise ValidationException("Permission key is required")
            
            permission = await self.create_permission(
                key=data['key'],
                description=data.get('description')
            )
            
            permission_data = {
                "id": str(permission.id),
                "key": permission.key,
                "description": permission.description,
                "created_at": permission.created_at.isoformat() if permission.created_at else None
            }
            
            return ServiceResult.success_result(
                message="Permission created successfully",
                data={"permission": permission_data},
                metadata={"permission_id": str(permission.id)}
            )
            
        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except Exception as e:
            logger.error(f"Error creating permission: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create permission",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    @log_timing("get_user_permissions_clean")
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
                metadata={"user_id": str(user_id), "error_type": type(e).__name__}
            )
    
    @log_timing("get_user_roles_clean")
    async def get_user_roles_data(self, user_id: UUID, filters: Optional[Dict[str, Any]] = None) -> ServiceResult[Dict[str, Any]]:
        """
        Get user roles using clean architecture patterns.
        
        Args:
            user_id: User UUID
            filters: Optional filters (account_id, workspace_id, include_inherited)
            
        Returns:
            ServiceResult with user roles data
        """
        logger.info(
            f"Getting user roles: {user_id}",
            extra={
                'user_id': str(user_id),
                'filters': filters,
                'operation': 'get_user_roles'
            }
        )
        
        try:
            filters = filters or {}
            roles = await self.get_user_roles(
                user_id=user_id,
                account_id=filters.get('account_id'),
                workspace_id=filters.get('workspace_id'),
                include_inherited=filters.get('include_inherited', True)
            )
            
            roles_data = []
            for role in roles:
                roles_data.append({
                    "id": str(role.id),
                    "name": role.name,
                    "slug": role.slug,
                    "description": role.description,
                    "is_system_role": role.is_system_role
                })
            
            return ServiceResult.success_result(
                message="User roles retrieved successfully",
                data={
                    "roles": roles_data,
                    "total": len(roles_data)
                },
                metadata={"user_id": str(user_id)}
            )
            
        except Exception as e:
            logger.error(f"Error getting user roles: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get user roles",
                errors=["SYSTEM_ERROR"],
                metadata={"user_id": str(user_id), "error_type": type(e).__name__}
            )
    
    @log_timing("get_effective_permissions_clean")
    async def get_effective_permissions_data(self, user_id: UUID, filters: Optional[Dict[str, Any]] = None) -> ServiceResult[Dict[str, Any]]:
        """
        Get effective permissions using clean architecture patterns.
        
        Args:
            user_id: User UUID
            filters: Optional filters (account_id, workspace_id)
            
        Returns:
            ServiceResult with effective permissions data
        """
        logger.info(
            f"Getting effective permissions: {user_id}",
            extra={
                'user_id': str(user_id),
                'filters': filters,
                'operation': 'get_effective_permissions'
            }
        )
        
        try:
            filters = filters or {}
            effective_permissions = await self.get_effective_permissions(
                user_id=user_id,
                account_id=filters.get('account_id'),
                workspace_id=filters.get('workspace_id')
            )
            
            granted_permissions = [key for key, granted in effective_permissions.items() if granted]
            denied_permissions = [key for key, granted in effective_permissions.items() if not granted]
            
            permissions_data = {
                "granted": granted_permissions,
                "denied": denied_permissions,
                "total_granted": len(granted_permissions),
                "total_denied": len(denied_permissions),
                "total_permissions": len(effective_permissions)
            }
            
            return ServiceResult.success_result(
                message="Effective permissions retrieved successfully",
                data=permissions_data,
                metadata={"user_id": str(user_id)}
            )
            
        except Exception as e:
            logger.error(f"Error getting effective permissions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get effective permissions",
                errors=["SYSTEM_ERROR"],
                metadata={"user_id": str(user_id), "error_type": type(e).__name__}
            )
    
    # ========================================================================
    # Original Methods (kept for backward compatibility)
    # ========================================================================
    
    @log_timing("check_permission_original")
    @logged_service_method(
        operation=ServiceOperation.READ,
        entity_type="Permission",
        capture_input=True,
        performance_threshold_ms=1500  # Security checks should be fast
    )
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
            
            user_role_repo = UserRoleRepository(
                self.session,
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
                # Enhanced security event logging for permission denials
                self.service_logger.warning(
                    "Permission access denied - security event",
                    extra={
                        'event_type': 'SECURITY_PERMISSION_DENIED',
                        'permission_key': permission_key,
                        'user_id': str(user_id),
                        'account_id': str(account_id) if account_id else None,
                        'workspace_id': str(workspace_id) if workspace_id else None,
                        'access_denied_by': 'rbac_system',
                        'security_event': True,
                        'requires_investigation': True,
                        'timestamp': datetime.utcnow().isoformat()
                    }
                )
                raise UnauthorizedException(f"Permission denied: {permission_key}")
            elif not has_permission:
                # Log denied access even when not raising exception
                self.service_logger.info(
                    "Permission check denied",
                    extra={
                        'event_type': 'PERMISSION_CHECK_DENIED',
                        'permission_key': permission_key,
                        'user_id': str(user_id),
                        'account_id': str(account_id) if account_id else None,
                        'workspace_id': str(workspace_id) if workspace_id else None,
                        'access_result': 'denied',
                        'security_audit': True
                    }
                )
            else:
                # Log successful permission checks for high-value permissions
                if any(keyword in permission_key.lower() for keyword in ['admin', 'delete', 'approve', 'create']):
                    self.service_logger.info(
                        "High-privilege permission granted",
                        extra={
                            'event_type': 'HIGH_PRIVILEGE_ACCESS_GRANTED',
                            'permission_key': permission_key,
                            'user_id': str(user_id),
                            'account_id': str(account_id) if account_id else None,
                            'workspace_id': str(workspace_id) if workspace_id else None,
                            'access_result': 'granted',
                            'privilege_level': 'high',
                            'security_audit': True
                        }
                    )
            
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
            
            user_role_repo = UserRoleRepository(
                self.session,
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
            
            user_role_repo = UserRoleRepository(
                self.session,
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
        description: Optional[str] = None
    ) -> Permission:
        """
        Create a new permission.
        
        Args:
            key: Permission key (e.g., "capex.create")
            description: Permission description
            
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
            
            permission_repo = PermissionRepository(
                self.session,
                current_user_id=self.current_user_id,
                request_id=self.request_id
            )
            
            permission = await permission_repo.create(
                key=key.lower(),
                description=description,
                created_by=self.current_user_id,
                updated_by=self.current_user_id
            )
            
            await self.session.commit()
            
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
            
            permission_repo = PermissionRepository(
                self.session,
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
                                "name": part,  # Use the key part as name since Permission has no name field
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
            role_repo = RoleRepository(
                self.session,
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
            permission_repo = PermissionRepository(
                self.session,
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