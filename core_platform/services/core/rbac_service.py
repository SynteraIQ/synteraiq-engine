"""
Production-ready RBAC Service with comprehensive role and permission management.

This service demonstrates best practices for:
1. Robust logging with context
2. Proper session lifecycle management
3. Clear transaction boundaries
4. Comprehensive error handling
5. Performance monitoring
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple, Set
from uuid import UUID
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.repositories import PermissionRepository
from core_platform.repositories import RoleRepository
from core_platform.repositories import UserRoleRepository
from core_platform.repositories import UserRepository

from core_platform.entities.core.rbac import Role, Permission, UserRole
from core_platform.entities.core.user import User

from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException,
    DatabaseException,
    ForbiddenException as PermissionDeniedException,
    UnauthorizedException
)

from core_platform.utils.logging import get_logger, log_timing, LogContext
from core_platform.utils.database import DatabaseContext, with_retry
from core_platform.utils.audit_decorator import audit_action, audit_security
from core_platform.services.audit_service import AuditService, AuditSeverity

logger = get_logger(__name__)


class RoleType(Enum):
    """Role types for categorization."""
    SYSTEM = "system"      # Built-in system roles
    CUSTOM = "custom"      # User-created roles
    TEMPLATE = "template"  # Template roles for cloning


class RbacService:
    """
    Enterprise-grade RBAC service with comprehensive audit and security.
    
    Key features:
    1. Full audit trail for all RBAC changes
    2. Permission inheritance and wildcards
    3. Role templates and cloning
    4. Scope-based permissions (global/account/workspace)
    5. Security-focused validation
    6. Performance optimizations with caching
    7. Compliance reporting
    """
    
    # System-defined roles that cannot be deleted
    SYSTEM_ROLES = ["super_admin", "admin", "viewer", "guest"]
    
    # Critical permissions that require extra validation
    CRITICAL_PERMISSIONS = [
        "system.*",
        "admin.*",
        "user.delete",
        "role.delete",
        "account.delete"
    ]
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """
        Initialize RBAC service with optional context.
        
        Args:
            session: Database session
            current_user_id: Current authenticated user
            request_id: Request ID for tracing
            session_id: Session ID for audit
        """
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.session_id = session_id
        self.log_context = LogContext(
            service="RbacService",
            request_id=request_id,
            user_id=str(current_user_id) if current_user_id else None
        )
        
        # Cache for permission checks (cleared on changes)
        self._permission_cache: Dict[str, Set[str]] = {}
    
    def _is_critical_permission(self, permission_key: str) -> bool:
        """
        Check if a permission is critical and requires extra validation.
        """
        for critical in self.CRITICAL_PERMISSIONS:
            if critical.endswith('*'):
                if permission_key.startswith(critical[:-1]):
                    return True
            elif permission_key == critical:
                return True
        return False
    
    def _validate_role_data(self, name: str, slug: str, description: Optional[str] = None):
        """
        Validate role data against security policies.
        """
        errors = []
        
        # Name validation
        if not name or not name.strip():
            errors.append("Role name is required")
        elif len(name) > 100:
            errors.append("Role name too long (max 100 characters)")
        
        # Slug validation
        if not slug or not slug.strip():
            errors.append("Role slug is required")
        elif not slug.replace('_', '').replace('-', '').isalnum():
            errors.append("Role slug must contain only letters, numbers, underscores, and hyphens")
        elif len(slug) > 50:
            errors.append("Role slug too long (max 50 characters)")
        
        # Check for reserved slugs
        reserved_slugs = ['admin', 'root', 'system', 'superuser']
        if slug.lower() in reserved_slugs and slug not in self.SYSTEM_ROLES:
            errors.append(f"Role slug '{slug}' is reserved")
        
        # Description validation
        if description and len(description) > 500:
            errors.append("Description too long (max 500 characters)")
        
        if errors:
            raise ValidationException("; ".join(errors))
    
    # ---------- Role Management ----------
    
    @log_timing("create_role")
    @with_retry(max_attempts=3)
    @audit_security("CREATE_ROLE")
    async def create_role(
        self,
        *,
        name: str,
        slug: str,
        account_id: UUID,
        description: Optional[str] = None,
        permission_keys: Optional[List[str]] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> Role:
        """
        Create a new role with optional initial permissions.
        
        Args:
            name: Display name for the role
            slug: Unique identifier slug (unique per account)
            account_id: Account ID for multi-tenancy
            description: Role description
            permission_keys: List of permission keys to assign
            current_user_id: User creating the role
            request_id: Request ID for tracing
            
        Returns:
            Created role with permissions
        """
        with self.log_context:
            logger.info(
                f"Creating role: {name} ({slug})",
                extra={
                    'role_name': name,
                    'role_slug': slug,
                    'permission_count': len(permission_keys) if permission_keys else 0,
                    'created_by': str(current_user_id or self.current_user_id) if (current_user_id or self.current_user_id) else 'system'
                }
            )
            
            # Comprehensive validation
            try:
                self._validate_role_data(name, slug, description)
            except ValidationException as e:
                logger.warning(f"Role validation failed: {e}")
                raise
            
            # Use provided session directly
            if not self.session:
                raise ValueError("Session is required for create_role")
            
            session = self.session
            
            role_repo = RoleRepository(
                session,
                current_user_id=current_user_id or self.current_user_id,
                request_id=request_id or self.request_id
            )
            perm_repo = PermissionRepository(session)
            audit_service = AuditService(session)
            
            try:
                    # Check for duplicate slug within the account
                    existing = await role_repo.get_by_slug(slug, account_id)
                    if existing:
                        logger.warning(
                            f"Duplicate role slug attempted: {slug}",
                            extra={
                                'existing_role_id': str(existing.id),
                                'existing_role_name': existing.name,
                                'attempted_by': str(current_user_id or self.current_user_id) if (current_user_id or self.current_user_id) else 'system'
                            }
                        )
                        
                        # Check if it's a soft-deleted role
                        if hasattr(existing, 'deleted_at') and existing.deleted_at:
                            error_msg = f"Role with slug '{slug}' previously existed (archived)"
                        else:
                            error_msg = f"Role with slug '{slug}' already exists"
                        
                        raise DuplicateResourceException(error_msg)
                    
                    # Validate and get permission IDs
                    permission_ids = []
                    critical_permissions = []
                    
                    if permission_keys:
                        for key in permission_keys:
                            # Check if permission exists
                            perm = await perm_repo.get_by_key(key, account_id=account_id)
                            if not perm:
                                logger.warning(
                                    f"Permission not found: {key}",
                                    extra={'role_slug': slug, 'permission_key': key, 'account_id': str(account_id)}
                                )
                                raise ResourceNotFoundException(f"Permission '{key}' not found")
                            
                            permission_ids.append(perm.id)
                            
                            # Track critical permissions
                            if self._is_critical_permission(key):
                                critical_permissions.append(key)
                    
                    # Warn about critical permissions
                    if critical_permissions:
                        logger.warning(
                            f"Role being created with critical permissions",
                            extra={
                                'role_slug': slug,
                                'critical_permissions': critical_permissions,
                                'created_by': str(current_user_id or self.current_user_id)
                            }
                        )
                    
                    # Create role with permissions
                    role = await role_repo.create_with_permissions(
                        name=name,
                        slug=slug,
                        account_id=account_id,
                        description=description,
                        permission_ids=permission_ids,
                        metadata={
                            'created_via': 'RbacService',
                            'role_type': RoleType.CUSTOM.value,
                            'has_critical_permissions': len(critical_permissions) > 0
                        }
                    )
                    
                    # Audit role creation
                    await audit_service.log_role_audit(
                        role_id=role.id,
                        action="ROLE_CREATED",
                        performed_by=current_user_id or self.current_user_id,
                        details={
                            'name': name,
                            'slug': slug,
                            'permissions': permission_keys or [],
                            'critical_permissions': critical_permissions,
                            'permission_count': len(permission_ids)
                        }
                    )
                    
                    # Clear permission cache
                    self._permission_cache.clear()
                    
                    logger.info(
                        f"Role created successfully: {slug}",
                        extra={
                            'role_id': str(role.id),
                            'role_name': name,
                            'permissions_assigned': len(permission_ids),
                            'has_critical': len(critical_permissions) > 0
                        }
                    )
                    
                    return role
                
            except IntegrityError as e:
                logger.error(
                    f"Database integrity error creating role",
                    extra={'role_slug': slug, 'error': str(e)},
                    exc_info=True
                )
                
                if 'unique' in str(e).lower():
                    raise DuplicateResourceException(f"Role with slug '{slug}' already exists")
                elif 'foreign key' in str(e).lower():
                    raise ValidationException("Invalid permission reference")
                else:
                    raise DatabaseException(f"Database constraint violation: {str(e)}")
            
            except DuplicateResourceException:
                raise
            
            except ResourceNotFoundException:
                raise
            
            except ValidationException:
                raise
            
            except Exception as e:
                logger.error(
                    f"Unexpected error creating role",
                    extra={'role_slug': slug, 'error': str(e)},
                    exc_info=True
                )
                raise DatabaseException(f"Failed to create role: {str(e)}")
    
    @log_timing("assign_role_to_user")
    @with_retry(max_attempts=3)
    @audit_security("ASSIGN_ROLE")
    async def assign_role_to_user(
        self,
        *,
        user_id: UUID,
        role_slug: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> UserRole:
        """
        Assign a role to a user with proper scoping.
        
        Args:
            user_id: User to assign role to
            role_slug: Role slug to assign
            account_id: Account scope (optional)
            workspace_id: Workspace scope (optional)
            reason: Reason for assignment
            current_user_id: User performing assignment
            request_id: Request ID for tracing
            
        Returns:
            Created UserRole assignment
        """
        with self.log_context:
            logger.info(
                f"Assigning role {role_slug} to user {user_id}",
                extra={
                    'user_id': str(user_id),
                    'role_slug': role_slug,
                    'account_id': str(account_id) if account_id else None,
                    'workspace_id': str(workspace_id) if workspace_id else None,
                    'assigned_by': str(current_user_id or self.current_user_id) if (current_user_id or self.current_user_id) else 'system',
                    'reason': reason
                }
            )
            
            # Validation
            if not user_id:
                raise ValidationException("User ID is required")
            if not role_slug:
                raise ValidationException("Role slug is required")
            
            # Check for scope conflicts
            if account_id and workspace_id:
                raise ValidationException("Cannot assign role with both account and workspace scope")
            
            # Initialize session
            if self.session:
                session = self.session
                own_session = False
            else:
                session = async_session()
                own_session = True
            
            try:
                async with DatabaseContext(session, "assign_role") as ctx:
                    role_repo = RoleRepository(
                        ctx.session,
                        current_user_id=current_user_id or self.current_user_id,
                        request_id=request_id or self.request_id
                    )
                    user_role_repo = UserRoleRepository(
                        ctx.session,
                        current_user_id=current_user_id or self.current_user_id,
                        request_id=request_id or self.request_id
                    )
                    user_repo = UserRepository(ctx.session)
                    audit_service = AuditService(ctx.session)
                
                    try:
                        # Validate user exists
                        user = await user_repo.get_by_id(user_id)
                        if not user:
                            logger.warning(
                                f"User not found for role assignment",
                                extra={'user_id': str(user_id), 'role_slug': role_slug}
                            )
                            raise ResourceNotFoundException(f"User {user_id} not found")
                        
                        # Get role by slug with permission loading
                        role = await role_repo.get_by_slug(role_slug, include_permissions=True)
                        if not role:
                            logger.warning(
                                f"Role not found for assignment",
                                extra={'role_slug': role_slug, 'user_id': str(user_id)}
                            )
                            raise ResourceNotFoundException(f"Role '{role_slug}' not found")
                        
                        # Check if assigning critical role
                        is_critical_role = role_slug in self.SYSTEM_ROLES or role_slug.startswith('admin')
                        if is_critical_role:
                            logger.warning(
                                f"Assigning critical role {role_slug}",
                                extra={
                                    'user_id': str(user_id),
                                    'role_slug': role_slug,
                                    'assigned_by': str(current_user_id or self.current_user_id)
                                }
                            )
                    
                        # Validate assignment
                        is_valid = await role_repo.validate_role_assignment(
                            user_id=user_id,
                            role_id=role.id,
                            account_id=account_id,
                            workspace_id=workspace_id
                        )
                        
                        if not is_valid:
                            logger.warning(
                                f"Invalid role assignment attempted",
                                extra={
                                    'user_id': str(user_id),
                                    'role_id': str(role.id),
                                    'role_slug': role_slug,
                                    'reason': 'Conflict or invalid scope'
                                }
                            )
                            
                            # Check if role already assigned
                            existing = await user_role_repo.get_user_role(
                                user_id=user_id,
                                role_id=role.id,
                                account_id=account_id,
                                workspace_id=workspace_id
                            )
                            if existing:
                                raise ValidationException(f"User already has role '{role_slug}' in this scope")
                            else:
                                raise ValidationException("Role assignment is invalid or conflicts with existing assignment")
                    
                        # Assign role in transaction with audit
                        async with ctx.transaction("assign_user_role"):
                            user_role = await user_role_repo.assign_role(
                                user_id=user_id,
                                role_id=role.id,
                                account_id=account_id,
                                workspace_id=workspace_id,
                                reason=reason or f"Role {role_slug} assigned"
                            )
                            
                            # Audit role assignment
                            await audit_service.log_change(
                                entity=user_role,
                                action="ROLE_ASSIGNED",
                                new_values={
                                    'user_id': str(user_id),
                                    'role_id': str(role.id),
                                    'role_slug': role_slug,
                                    'account_id': str(account_id) if account_id else None,
                                    'workspace_id': str(workspace_id) if workspace_id else None
                                },
                                reason=reason or f"Role {role_slug} assigned to user",
                                metadata={
                                    'assigned_by': str(current_user_id or self.current_user_id) if (current_user_id or self.current_user_id) else 'system',
                                    'scope': self._get_scope_string(account_id, workspace_id)
                                },
                                severity=AuditSeverity.CRITICAL if is_critical_role else AuditSeverity.LOW
                            )
                            
                            # Clear permission cache for user
                            cache_key = f"user:{user_id}"
                            if cache_key in self._permission_cache:
                                del self._permission_cache[cache_key]
                            
                            logger.info(
                                f"Role assignment successful",
                                extra={
                                    'user_id': str(user_id),
                                    'user_role_id': str(user_role.id),
                                    'role_slug': role_slug,
                                    'scope': self._get_scope_string(account_id, workspace_id),
                                    'is_critical': is_critical_role
                                }
                            )
                            
                            return user_role
                            
                    except IntegrityError as e:
                        logger.error(
                            f"Database integrity error assigning role",
                            extra={
                                'user_id': str(user_id),
                                'role_slug': role_slug,
                                'error': str(e)
                            },
                            exc_info=True
                        )
                        
                        if 'unique' in str(e).lower():
                            raise DuplicateResourceException("Role assignment already exists")
                        elif 'foreign key' in str(e).lower():
                            raise ValidationException("Invalid user or role reference")
                        else:
                            raise DatabaseException(f"Database constraint violation: {str(e)}")
                    
                    except ResourceNotFoundException:
                        raise
                    
                    except ValidationException:
                        raise
                    
                    except Exception as e:
                        logger.error(
                            f"Unexpected error assigning role",
                            extra={
                                'user_id': str(user_id),
                                'role_slug': role_slug,
                                'error': str(e)
                            },
                            exc_info=True
                        )
                        raise DatabaseException(f"Failed to assign role: {str(e)}")
                        
            finally:
                if own_session:
                    await session.close()
    
    def _get_scope_string(self, account_id: Optional[UUID], workspace_id: Optional[UUID]) -> str:
        """Get human-readable scope string."""
        if workspace_id:
            return f"workspace:{workspace_id}"
        elif account_id:
            return f"account:{account_id}"
        else:
            return "global"
    
    # ---------- Permission Management ----------
    
    @log_timing("check_permission")
    async def check_permission(
        self,
        *,
        user_id: UUID,
        permission_key: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> bool:
        """
        Check if a user has a specific permission.
        
        Args:
            user_id: User to check
            permission_key: Permission key to check
            account_id: Account context
            workspace_id: Workspace context
            request_id: Request ID for tracing
            
        Returns:
            True if user has permission
        """
        with self.log_context:
            # Check cache first
            cache_key = f"user:{user_id}:perm:{permission_key}:{account_id}:{workspace_id}"
            if cache_key in self._permission_cache:
                cached_result = self._permission_cache.get(cache_key)
                logger.debug(
                    f"Permission check from cache: {cached_result}",
                    extra={
                        'user_id': str(user_id),
                        'permission': permission_key,
                        'cached': True
                    }
                )
                return cached_result
            
            logger.debug(
                f"Checking permission: {permission_key} for user {user_id}",
                extra={
                    'user_id': str(user_id),
                    'permission': permission_key,
                    'context': self._get_scope_string(account_id, workspace_id),
                    'cached': False
                }
            )
            
            # Use provided session directly
            if not self.session:
                raise ValueError("Session is required for check_permission")
            
            session = self.session
            has_permission = False
            
            try:
                user_role_repo = UserRoleRepository(
                    session,
                    request_id=request_id or self.request_id
                )
                
                has_permission = await user_role_repo.has_permission(
                    user_id=user_id,
                    permission_key=permission_key,
                    account_id=account_id,
                    workspace_id=workspace_id
                )
                
                # Cache the result
                self._permission_cache[cache_key] = has_permission
                
                # Log permission check result
                if has_permission:
                    logger.debug(
                        f"Permission granted: {permission_key}",
                        extra={
                            'user_id': str(user_id),
                            'permission': permission_key,
                            'granted': True
                        }
                    )
                else:
                    logger.debug(
                        f"Permission denied: {permission_key}",
                        extra={
                            'user_id': str(user_id),
                            'permission': permission_key,
                            'granted': False
                        }
                    )
                    
            except Exception as e:
                logger.error(f"Error checking permission: {e}")
                has_permission = False
            
            return has_permission
    
    @log_timing("get_user_permissions")
    async def get_user_permissions(
        self,
        *,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> List[str]:
        """
        Get all permissions for a user in a specific context.
        
        Args:
            user_id: User to get permissions for
            account_id: Account context
            workspace_id: Workspace context
            request_id: Request ID for tracing
            
        Returns:
            List of permission keys
        """
        with LogContext(request_id=request_id):
            logger.debug(
                "Getting user permissions",
                extra={
                    'user_id': str(user_id),
                    'context': self._get_scope_string(account_id, workspace_id)
                }
            )
            
            async with DatabaseContext(async_session, "get_permissions") as ctx:
                user_role_repo = UserRoleRepository(ctx.session, request_id=request_id)
                
                permissions = await user_role_repo.get_user_permissions(
                    user_id=user_id,
                    account_id=account_id,
                    workspace_id=workspace_id
                )
                
                permission_keys = [p.key for p in permissions]
                
                logger.debug(
                    f"User has {len(permission_keys)} permissions",
                    extra={
                        'user_id': str(user_id),
                        'permission_count': len(permission_keys)
                    }
                )
                
                return permission_keys
    
    # ---------- Role Assignment Management ----------
    
    @log_timing("remove_role_from_user")
    @with_retry(max_attempts=3)
    async def remove_role_from_user(
        self,
        *,
        user_id: UUID,
        role_slug: str,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        reason: Optional[str] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> bool:
        """
        Remove a role from a user.
        
        Args:
            user_id: User to remove role from
            role_slug: Role slug to remove
            account_id: Account scope
            workspace_id: Workspace scope
            reason: Reason for removal
            current_user_id: User performing removal
            request_id: Request ID for tracing
            
        Returns:
            True if removed successfully
        """
        with LogContext(request_id=request_id):
            logger.info(
                "Removing role from user",
                extra={
                    'user_id': str(user_id),
                    'role_slug': role_slug,
                    'context': self._get_scope_string(account_id, workspace_id)
                }
            )
            
            async with DatabaseContext(async_session, "remove_role") as ctx:
                role_repo = RoleRepository(
                    ctx.session,
                    current_user_id=current_user_id,
                    request_id=request_id
                )
                user_role_repo = UserRoleRepository(
                    ctx.session,
                    current_user_id=current_user_id,
                    request_id=request_id
                )
                
                # Get role by slug
                role = await role_repo.get_by_slug(role_slug)
                if not role:
                    raise ResourceNotFoundException(f"Role '{role_slug}' not found")
                
                # Remove role in transaction
                async with ctx.transaction("remove_user_role"):
                    removed = await user_role_repo.remove_role(
                        user_id=user_id,
                        role_id=role.id,
                        account_id=account_id,
                        workspace_id=workspace_id,
                        reason=reason,
                        hard_delete=False  # Soft delete for audit trail
                    )
                    
                    if removed:
                        logger.info(
                            f"Removed role {role_slug} from user {user_id}",
                            extra={
                                'user_id': str(user_id),
                                'role_slug': role_slug
                            }
                        )
                    else:
                        logger.warning(
                            f"Role {role_slug} not found for user {user_id}",
                            extra={
                                'user_id': str(user_id),
                                'role_slug': role_slug
                            }
                        )
                    
                    return removed
    
    @log_timing("get_user_roles")
    async def get_user_roles(
        self,
        *,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        include_inherited: bool = True,
        request_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get all roles for a user.
        
        Args:
            user_id: User to get roles for
            account_id: Account context
            workspace_id: Workspace context
            include_inherited: Include higher-scope roles
            request_id: Request ID for tracing
            
        Returns:
            List of role dictionaries with details
        """
        logger.debug(
            "Getting user roles",
            extra={
                'user_id': str(user_id),
                'context': self._get_scope_string(account_id, workspace_id),
                'include_inherited': include_inherited
            }
        )
        
        # Use provided session or create new one
        if self.session:
            session = self.session
            own_session = False
        else:
            from core_platform.db.async_session import AsyncSessionLocal
            session = AsyncSessionLocal()
            own_session = True
        
        try:
            user_role_repo = UserRoleRepository(session, request_id=request_id)
            
            roles = await user_role_repo.get_user_roles(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id,
                include_inherited=include_inherited
            )
            
            role_data = []
            for role in roles:
                role_data.append({
                    "id": str(role.id),
                    "name": role.name,
                    "slug": role.slug,
                    "description": role.description,
                    "permission_count": len(role.role_permissions) if hasattr(role, 'role_permissions') and role.role_permissions else 0
                })
            
            logger.debug(
                f"User has {len(role_data)} roles",
                extra={
                    'user_id': str(user_id),
                    'role_count': len(role_data)
                }
            )
            
            return role_data
            
        finally:
            if own_session:
                await session.close()
    
    # ---------- System Setup ----------
    
    @log_timing("create_standard_roles")
    @with_retry(max_attempts=3)
    async def create_standard_roles(
        self,
        *,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> List[Role]:
        """
        Create standard system roles with permissions.
        
        Args:
            current_user_id: User creating roles
            request_id: Request ID for tracing
            
        Returns:
            List of created roles
        """
        with LogContext(request_id=request_id):
            logger.info("Creating standard system roles")
            
            standard_roles = [
                {
                    "name": "Super Admin",
                    "slug": "super_admin",
                    "description": "Full system access",
                    "permissions": ["system.admin"]
                },
                {
                    "name": "Admin",
                    "slug": "admin",
                    "description": "Administrative access",
                    "permissions": [
                        "account.read", "account.update",
                        "user.create", "user.read", "user.update", "user.manage_roles",
                        "workspace.create", "workspace.read", "workspace.update", "workspace.manage_members",
                        "role.read"
                    ]
                },
                {
                    "name": "Manager",
                    "slug": "manager",
                    "description": "Management access",
                    "permissions": [
                        "account.read",
                        "user.read", "user.update",
                        "workspace.read", "workspace.update", "workspace.manage_members",
                        "capex.create", "capex.read", "capex.update", "capex.approve"
                    ]
                },
                {
                    "name": "User",
                    "slug": "user",
                    "description": "Standard user access",
                    "permissions": [
                        "account.read",
                        "user.read",
                        "workspace.read",
                        "capex.create", "capex.read", "capex.update"
                    ]
                },
                {
                    "name": "Viewer",
                    "slug": "viewer",
                    "description": "Read-only access",
                    "permissions": [
                        "account.read",
                        "user.read",
                        "workspace.read",
                        "capex.read"
                    ]
                }
            ]
            
            async with DatabaseContext(async_session, "create_standard_roles") as ctx:
                perm_repo = PermissionRepository(ctx.session)
                
                # First create standard permissions
                await perm_repo.create_standard_permissions()
                
                created_roles = []
                for role_data in standard_roles:
                    try:
                        role = await self.create_role(
                            name=role_data["name"],
                            slug=role_data["slug"],
                            description=role_data["description"],
                            permission_keys=role_data["permissions"],
                            current_user_id=current_user_id,
                            request_id=request_id
                        )
                        created_roles.append(role)
                        logger.info(f"Created standard role: {role_data['slug']}")
                    except DuplicateResourceException:
                        logger.debug(f"Standard role already exists: {role_data['slug']}")
                
                logger.info(f"Created {len(created_roles)} standard roles")
                return created_roles
    
    # ---------- Helper Methods ----------
    
    def _get_scope_string(
        self,
        account_id: Optional[UUID],
        workspace_id: Optional[UUID]
    ) -> str:
        """Get human-readable scope string."""
        if workspace_id:
            return f"workspace:{workspace_id}"
        elif account_id:
            return f"account:{account_id}"
        else:
            return "global"
    
    # ---------- API Support Methods (For Routers) ----------
    
    async def check_user_permission(
        self,
        user_id: UUID,
        permission_key: str,
        resource_id: Optional[UUID] = None,
        resource_type: Optional[str] = None
    ) -> Tuple[bool, List[str], Optional[str]]:
        """
        Check if a user has a specific permission and return their roles.
        Designed for router use - coordinates with other services.
        
        Returns:
            Tuple of (has_permission, role_names, message)
        """
        from core_platform.repositories import AccountMembershipRepository
        
        if not self.session:
            return (False, [], "Session required")
        
        try:
            # Get user's account membership
            membership_repo = AccountMembershipRepository(self.session)
            membership = await membership_repo.get_user_membership(user_id)
            
            if not membership:
                return (False, [], "User account membership not found")
            
            # Get user's roles
            user_roles = await self.get_user_roles(
                user_id=user_id,
                account_id=membership.account_id,
                request_id=self.request_id
            )
            
            role_names = [role["name"] for role in user_roles] if user_roles else []
            
            # Check permission
            has_permission = await self.check_permission(
                user_id=user_id,
                permission_key=permission_key,
                account_id=membership.account_id,
                request_id=self.request_id
            )
            
            message = "Permission granted" if has_permission else "Permission denied"
            return (has_permission, role_names, message)
            
        except Exception as e:
            logger.error(f"Error in check_user_permission: {e}")
            return (False, [], f"Error: {str(e)}")
    
    async def get_user_permissions_detail(
        self,
        user_id: UUID
    ) -> Dict[str, Any]:
        """
        Get detailed permissions and roles for a user.
        Designed for router use - returns formatted data.
        """
        from core_platform.repositories import UserRepository, AccountMembershipRepository
        
        if self.session:
            session = self.session
            own_session = False
        else:
            session = async_session()
            own_session = True
        
        try:
            # Get user details
            user_repo = UserRepository(session)
            user = await user_repo.get_by_id(user_id)
            
            if not user:
                raise ResourceNotFoundException("User not found")
            
            # Get account membership
            membership_repo = AccountMembershipRepository(session)
            membership = await membership_repo.get_user_membership(user_id)
            
            if not membership:
                return {
                    "user_id": user_id,
                    "email": user.email,
                    "roles": [],
                    "permissions": [],
                    "total_permissions": 0
                }
            
            # Get roles with details
            user_roles = await self.get_user_roles(
                user_id=user_id,
                account_id=membership.account_id,
                include_inherited=True,
                request_id=self.request_id
            )
            
            # Get permissions
            permission_keys = await self.get_user_permissions(
                user_id=user_id,
                account_id=membership.account_id,
                request_id=self.request_id
            )
            
            # Get permission details from repository
            perm_repo = PermissionRepository(session)
            permissions_data = []
            for key in permission_keys:
                perm = await perm_repo.get_by_key(key, account_id=membership.account_id)
                if perm:
                    permissions_data.append({
                        "id": str(perm.id),
                        "key": perm.key,
                        "description": perm.description
                    })
            
            return {
                "user_id": user_id,
                "email": user.email,
                "roles": user_roles,
                "permissions": permissions_data,
                "total_permissions": len(permissions_data)
            }
            
        finally:
            if own_session:
                await session.close()
    
    async def get_account_roles(
        self,
        account_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        Get all roles for an account.
        Designed for router use.
        """
        if self.session:
            session = self.session
            own_session = False
        else:
            session = async_session()
            own_session = True
        
        try:
            role_repo = RoleRepository(session)
            roles = await role_repo.find_by_account(account_id)
            
            return [
                {
                    "id": str(role.id),
                    "name": role.name,
                    "slug": role.slug,
                    "description": role.description
                }
                for role in roles
            ]
            
        finally:
            if own_session:
                await session.close()
    
    async def get_account_permissions(
        self,
        account_id: UUID
    ) -> List[Dict[str, Any]]:
        """
        Get all permissions for an account.
        Designed for router use.
        """
        if self.session:
            session = self.session
            own_session = False
        else:
            session = async_session()
            own_session = True
        
        try:
            perm_repo = PermissionRepository(session)
            permissions = await perm_repo.find_by_account(account_id)
            
            return [
                {
                    "id": str(perm.id),
                    "key": perm.key,
                    "description": perm.description
                }
                for perm in permissions
            ]
            
        finally:
            if own_session:
                await session.close()
    
    async def check_admin_permission(
        self,
        user_id: UUID,
        target_user_id: UUID
    ) -> bool:
        """
        Check if a user has admin permission to view another user's data.
        """
        # Users can always view their own data
        if user_id == target_user_id:
            return True
        
        # Check for admin roles
        user_roles = await self.get_user_roles(
            user_id=user_id,
            request_id=self.request_id
        )
        
        admin_role_slugs = ['super-admin', 'super_admin', 'account-admin', 'admin']
        for role in user_roles:
            if role.get('slug') in admin_role_slugs:
                return True
        
        # Check for specific permission
        has_permission = await self.check_permission(
            user_id=user_id,
            permission_key="user.read",
            request_id=self.request_id
        )
        
        return has_permission