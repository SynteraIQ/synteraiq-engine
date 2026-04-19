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

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories import UserRoleRepository, PermissionRepository
from core_platform.entities.core.rbac import Permission
from core_platform.utils.logging import get_logger, log_timing
from core_platform.services.audit import audit_event
from core_platform.exceptions.business import ValidationException, DuplicateResourceException, ResourceNotFoundException
from core_platform.services.error_codes import (
    ErrorCode,
    get_error_metadata,
    get_error_message,
    determine_severity
)
from core_platform.constants import (
    CAPEX_PROPOSAL_INITIATION_PERMISSION_KEYS,
    is_read_permission_key,
)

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

            # Log critical permission checks with severity
            if self._is_critical_permission(permission_key):
                severity = determine_severity(
                    ErrorCode.INSUFFICIENT_PERMISSIONS if not has_permission
                    else ErrorCode.AUTHORIZATION_FAILED
                )
                log_level = logger.critical if severity.value == "critical" else logger.warning
                log_level(
                    f"Critical permission check: {permission_key}",
                    extra={
                        "user_id": str(user_id),
                        "permission": permission_key,
                        "granted": has_permission,
                        "account_id": str(account_id) if account_id else None,
                        "workspace_id": str(workspace_id) if workspace_id else None,
                        "severity": severity.value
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

        except ValidationException as e:
            error_metadata = get_error_metadata(
                ErrorCode.VALIDATION_ERROR,
                context={'permission_key': permission_key, 'user_id': str(user_id)},
                details=str(e)
            )
            logger.warning(
                "Invalid permission check request",
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.VALIDATION_ERROR),
                errors=[ErrorCode.VALIDATION_ERROR.value],
                metadata=error_metadata
            )
        except Exception as e:
            error_metadata = get_error_metadata(
                ErrorCode.SYSTEM_ERROR,
                context={
                    'operation': 'check_permission',
                    'permission_key': permission_key,
                    'user_id': str(user_id),
                    'exception_type': type(e).__name__
                },
                details=str(e)
            )
            logger.error(
                "Error checking permission",
                exc_info=True,
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.SYSTEM_ERROR),
                errors=[ErrorCode.SYSTEM_ERROR.value],
                metadata=error_metadata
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
            error_metadata = get_error_metadata(
                ErrorCode.SYSTEM_ERROR,
                context={
                    'operation': 'check_permissions_batch',
                    'user_id': str(user_id),
                    'permission_count': len(permission_keys),
                    'exception_type': type(e).__name__
                },
                details=str(e)
            )
            logger.error(
                "Error checking permissions batch",
                exc_info=True,
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.SYSTEM_ERROR),
                errors=[ErrorCode.SYSTEM_ERROR.value],
                metadata=error_metadata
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
            error_metadata = get_error_metadata(
                ErrorCode.SYSTEM_ERROR,
                context={
                    'operation': 'get_user_permissions',
                    'user_id': str(user_id),
                    'account_id': str(account_id) if account_id else None,
                    'workspace_id': str(workspace_id) if workspace_id else None,
                    'exception_type': type(e).__name__
                },
                details=str(e)
            )
            logger.error(
                "Error getting user permissions",
                exc_info=True,
                extra=error_metadata
            )
            return ServiceResult.error_result(
                message=get_error_message(ErrorCode.SYSTEM_ERROR),
                errors=[ErrorCode.SYSTEM_ERROR.value],
                metadata=error_metadata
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
                    # Broad capex.admin must not imply drafting/submitting proposals
                    if (
                        perm == "capex.admin"
                        and requested in CAPEX_PROPOSAL_INITIATION_PERMISSION_KEYS
                    ):
                        continue
                    return True

        # system.admin: explicit guarantee for all read-like keys (stable contract)
        if 'system.admin' in available:
            if is_read_permission_key(requested):
                return True
            if requested in CAPEX_PROPOSAL_INITIATION_PERMISSION_KEYS:
                return False
            return True

        # Wildcard *.admin (never implies CapEx proposal create/submit)
        if '*.admin' in available:
            if requested in CAPEX_PROPOSAL_INITIATION_PERMISSION_KEYS:
                return False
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
        permission_key: str,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[bool]:
        """
        Validate if permission key exists and is valid.

        Args:
            permission_key: Permission key to validate
            account_id: Account ID to scope permission lookup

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
                exists = await perm_repo.get_by_key(permission_key, account_id)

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

    # ---------- CRUD Operations ----------

    @audit_event(
        event_type="permission.created",
        entity_type="permission",
        extract_entity_id=lambda result: result.data.id if hasattr(result.data, 'id') else None,
        extract_payload=lambda args, kwargs, result: {
            "id": str(result.data.id) if hasattr(result.data, 'id') else None,
            "key": result.data.key if hasattr(result.data, 'key') else kwargs.get("key"),
            "description": kwargs.get("description"),
            "category": kwargs.get("category", "custom")
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("created_by")
    )
    async def create_permission(
        self,
        key: str,
        description: str,
        category: str = "custom",
        is_system: bool = False,
        account_id: Optional[UUID] = None,
        created_by: Optional[UUID] = None
    ) -> ServiceResult[Permission]:
        """
        Create a new permission.

        Args:
            key: Permission key (e.g., "proposal.approve")
            description: Human-readable description
            category: Permission category (system/platform/domain/custom)
            is_system: Whether this is a system permission
            created_by: User creating the permission

        Returns:
            ServiceResult with created permission
        """
        try:
            # Validate permission key format
            validation_result = await self.validate_permission_key(key, account_id)
            if not validation_result.success and key != '*':
                # Only fail if it's an invalid format, not just missing
                if validation_result.errors:
                    return validation_result

            # Check for duplicates
            perm_repo = PermissionRepository(self.session)
            existing = await perm_repo.get_by_key(key, account_id)
            if existing:
                raise DuplicateResourceException(f"Permission '{key}' in account {account_id} already exists")

            # Create permission (only with fields that exist in the entity)
            permission = Permission(
                key=key,
                description=description,
                account_id=account_id,
                created_by=created_by
            )

            self.session.add(permission)

            # Clear cache for all users
            self.clear_cache()

            logger.info(f"Created permission: {key}")

            return ServiceResult.success_result(
                message=f"Permission '{key}' created successfully",
                data=permission,
                metadata={"permission_id": str(permission.id)}
            )

        except DuplicateResourceException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["DUPLICATE_PERMISSION"],
                metadata={"key": key}
            )
        except Exception as e:
            logger.error(f"Error creating permission: {e}", exc_info=True)
            # FastAPI handles rollback automatically on exceptions
            return ServiceResult.error_result(
                message="Failed to create permission",
                errors=[str(e)]
            )

    @audit_event(
        event_type="permission.updated",
        entity_type="permission",
        extract_entity_id=lambda result: result.data.id if hasattr(result.data, 'id') else kwargs.get("permission_id"),
        extract_payload=lambda args, kwargs, result: {
            "id": str(result.data.id) if hasattr(result.data, 'id') else str(kwargs.get("permission_id")),
            **kwargs.get("data", {})
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("updated_by")
    )
    async def update_permission(
        self,
        permission_id: UUID,
        data: Dict[str, Any],
        updated_by: Optional[UUID] = None
    ) -> ServiceResult[Permission]:
        """
        Update an existing permission.

        Args:
            permission_id: Permission ID to update
            data: Fields to update
            updated_by: User updating the permission

        Returns:
            ServiceResult with updated permission
        """
        try:
            perm_repo = PermissionRepository(self.session)
            permission = await perm_repo.get_by_id(permission_id)

            if not permission:
                raise ResourceNotFoundException(f"Permission {permission_id} not found")

            # Don't allow updating system permissions
            if permission.is_system_permission:
                return ServiceResult.error_result(
                    message="Cannot modify system permissions",
                    errors=["PERMISSION_IMMUTABLE"],
                    metadata={"permission_id": str(permission_id)}
                )

            # Update allowed fields
            allowed_fields = ['description', 'category']
            for field in allowed_fields:
                if field in data:
                    setattr(permission, field, data[field])

            if updated_by:
                permission.updated_by = updated_by

            # Clear cache for all users
            self.clear_cache()

            logger.info(f"Updated permission: {permission.key}")

            return ServiceResult.success_result(
                message=f"Permission updated successfully",
                data=permission,
                metadata={"permission_id": str(permission_id)}
            )

        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["PERMISSION_NOT_FOUND"],
                metadata={"permission_id": str(permission_id)}
            )
        except Exception as e:
            logger.error(f"Error updating permission: {e}", exc_info=True)
            # FastAPI handles rollback automatically on exceptions
            return ServiceResult.error_result(
                message="Failed to update permission",
                errors=[str(e)]
            )

    @audit_event(
        event_type="permission.deleted",
        entity_type="permission",
        extract_entity_id=lambda result: kwargs.get("permission_id"),
        extract_payload=lambda args, kwargs, result: {
            "permission_id": str(kwargs.get("permission_id")),
            "deleted": result.data if isinstance(result.data, bool) else True
        }
    )
    async def delete_permission(
        self,
        permission_id: UUID
    ) -> ServiceResult[bool]:
        """
        Delete a permission.

        Args:
            permission_id: Permission ID to delete

        Returns:
            ServiceResult with success status
        """
        try:
            perm_repo = PermissionRepository(self.session)
            permission = await perm_repo.get_by_id(permission_id)

            if not permission:
                raise ResourceNotFoundException(f"Permission {permission_id} not found")

            # Don't allow deleting system permissions
            if permission.is_system_permission:
                return ServiceResult.error_result(
                    message="Cannot delete system permissions",
                    errors=["PERMISSION_IMMUTABLE"],
                    metadata={"permission_id": str(permission_id)}
                )

            # Check if permission is in use by any roles
            # This would require checking role_permissions table
            # For now, we'll proceed with deletion

            await self.session.delete(permission)

            # Clear cache for all users
            self.clear_cache()

            logger.info(f"Deleted permission: {permission.key}")

            return ServiceResult.success_result(
                message=f"Permission deleted successfully",
                data=True,
                metadata={"permission_id": str(permission_id)}
            )

        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["PERMISSION_NOT_FOUND"],
                metadata={"permission_id": str(permission_id)}
            )
        except Exception as e:
            logger.error(f"Error deleting permission: {e}", exc_info=True)
            # FastAPI handles rollback automatically on exceptions
            return ServiceResult.error_result(
                message="Failed to delete permission",
                errors=[str(e)]
            )

    async def list_permissions(
        self,
        account_id: Optional[UUID] = None,
        filters: Optional[Dict[str, Any]] = None,
        page: int = 1,
        page_size: int = 50
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List permissions with optional filtering.

        Args:
            account_id: Account ID for tenant isolation
            filters: Optional filters (category, is_system, search)
            page: Page number
            page_size: Items per page

        Returns:
            ServiceResult with paginated permissions
        """
        try:
            perm_repo = PermissionRepository(self.session)
            filters = filters or {}

            # Use repository find_many with filters (clean architecture)
            filter_kwargs = {}

            if account_id:
                filter_kwargs['account_id'] = account_id

            if 'category' in filters:
                filter_kwargs['category'] = filters['category']

            if 'is_system' in filters:
                filter_kwargs['is_system_permission'] = filters['is_system']

            # Get all permissions matching filters
            # Note: Search filtering handled in-memory for simplicity
            all_permissions = await perm_repo.find_many(filters=filter_kwargs)

            # Apply search filter in-memory if provided
            if 'search' in filters and filters['search']:
                search_term = filters['search'].lower()
                all_permissions = [
                    p for p in all_permissions
                    if search_term in p.key.lower() or
                       (p.description and search_term in p.description.lower())
                ]

            # Sort by category and key
            all_permissions.sort(key=lambda p: (p.category or '', p.key))

            # Calculate pagination
            total = len(all_permissions)
            offset = (page - 1) * page_size
            permissions = all_permissions[offset:offset + page_size]

            # Format response
            permissions_data = []
            for perm in permissions:
                permissions_data.append({
                    "id": str(perm.id),
                    "key": perm.key,
                    "description": perm.description,
                    "category": perm.category,
                    "is_system": perm.is_system_permission,
                    "created_at": perm.created_at.isoformat() if perm.created_at else None
                })

            return ServiceResult.success_result(
                message=f"Retrieved {len(permissions_data)} permissions",
                data={
                    "permissions": permissions_data,
                    "total": total,
                    "page": page,
                    "page_size": page_size,
                    "total_pages": (total + page_size - 1) // page_size
                },
                metadata={"filters": filters}
            )

        except Exception as e:
            logger.error(f"Error listing permissions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list permissions",
                errors=[str(e)]
            )

    async def get_permission_by_key(
        self,
        key: str
    ) -> ServiceResult[Optional[Permission]]:
        """
        Get permission by key.

        Args:
            key: Permission key

        Returns:
            ServiceResult with permission or None
        """
        try:
            perm_repo = PermissionRepository(self.session)
            permission = await perm_repo.get_by_key(key)

            if not permission:
                return ServiceResult.warning_result(
                    message=f"Permission '{key}' not found",
                    data=None,
                    warnings=[f"Permission key '{key}' does not exist"]
                )

            return ServiceResult.success_result(
                message="Permission retrieved successfully",
                data=permission,
                metadata={"key": key}
            )

        except Exception as e:
            logger.error(f"Error getting permission by key: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get permission",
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

    # ========================================================================
    # Tool-Specific Methods (for AI Platform Integration)
    # ========================================================================

    async def check_user_permissions_with_result(
        self,
        *,
        user_id: Optional[UUID] = None,
        email: Optional[str] = None,
        resource: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Check what permissions a user has (optimized for tool usage).

        Args:
            user_id: User ID
            email: User email (requires lookup)
            resource: Optional resource filter (e.g., "proposals", "users")

        Returns:
            ServiceResult with user permissions, roles, and access map
        """
        try:
            if not user_id and not email:
                return ServiceResult.error_result(
                    message="Either user_id or email is required",
                    errors=["Missing identifier"],
                    metadata={}
                )

            # If email provided, look up user
            if email and not user_id:
                from core_platform.repositories.core.user import UserRepository
                user_repo = UserRepository(self.session)
                user = await user_repo.get_by_email(email)
                if not user:
                    return ServiceResult.error_result(
                        message="User not found",
                        errors=["User does not exist"],
                        metadata={"email": email}
                    )
                user_id = user.id

            # Get user permissions
            result = await self.get_user_permissions(user_id)
            
            if not result.success or not result.data:
                return result

            permissions_list = result.data.get("permissions", [])
            
            # Extract unique permission keys and roles
            permission_keys = [p.get("key") for p in permissions_list if p.get("key")]
            role_names = list(set([p.get("role_name") for p in permissions_list if p.get("role_name")]))

            # Build can_access map for resource if specified
            can_access = {}
            if resource:
                # Check common actions for the resource
                common_actions = ["read", "create", "update", "delete"]
                for action in common_actions:
                    perm_key = f"{resource}.{action}"
                    can_access[action] = perm_key in permission_keys

            return ServiceResult.success_result(
                message=f"Found {len(permission_keys)} permissions for user",
                data={
                    "permissions": permission_keys,
                    "roles": role_names,
                    "can_access": can_access,
                },
                metadata={
                    "user_id": str(user_id),
                    "resource": resource,
                }
            )

        except Exception as exc:
            logger.error(f"Failed to check user permissions: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to check user permissions",
                errors=[str(exc)],
                metadata={}
            )

    async def list_permissions_with_result(
        self,
        *,
        category: Optional[str] = None,
        search_term: Optional[str] = None,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List all available system permissions (optimized for tool usage).

        Args:
            category: Filter by category (users, roles, proposals, etc.)
            search_term: Search by permission key or description
            account_id: Optional account filter

        Returns:
            ServiceResult with permissions list and categories
        """
        try:
            filters = {}
            if category:
                filters["category"] = category
            if search_term:
                filters["search"] = search_term

            result = await self.list_permissions(
                account_id=account_id,
                filters=filters,
                page=1,
                page_size=200  # Get all permissions (typically < 200)
            )

            if not result.success or not result.data:
                return result

            permissions = result.data.get("permissions", [])
            
            # Extract unique categories
            categories = sorted(set([p.get("category") for p in permissions if p.get("category")]))

            return ServiceResult.success_result(
                message=f"Found {len(permissions)} permissions",
                data={
                    "permissions": permissions,
                    "categories": categories,
                    "total_count": len(permissions),
                },
                metadata={
                    "category": category,
                    "search_term": search_term,
                }
            )

        except Exception as exc:
            logger.error(f"Failed to list permissions: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list permissions",
                errors=[str(exc)],
                metadata={}
            )


