"""
Production-ready User Service with comprehensive user management.

This service demonstrates best practices for:
1. Robust logging with context
2. Proper session lifecycle management
3. Clear transaction boundaries
4. Comprehensive error handling
5. Performance monitoring
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone, timedelta
import secrets
import string
import re

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update, select, and_, or_

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.repositories import UserRepository
from core_platform.repositories import AccountMembershipRepository
from core_platform.repositories import WorkspaceMembershipRepository
from core_platform.repositories import UserRoleRepository
from core_platform.repositories import DepartmentMembershipRepository
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership, DepartmentMembership
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.department import Department
from core_platform.entities.playbook import RoleMap
from core_platform.entities.enums import UserStatus

from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException,
    DatabaseException,
    AuthenticationException,
    UnauthorizedException,
    RateLimitException
)

from core_platform.utils.logging import get_logger, log_timing, LogContext
from core_platform.utils.database import with_retry
# Validation methods are now part of BaseService and local methods
from core_platform.auth.password import hash_password, verify_password
from core_platform.services.audit import audit_event
# TODO: Remove deprecated AuditService usage (lines 725, 972) - migrate to @audit_event decorator
# from core_platform.services.audit_service import AuditService  # REMOVED - deprecated
from core_platform.utils.audit_enums import AuditSeverity
from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.core.user_role_service import UserRoleService
from core_platform.services.core.department_service import DepartmentService
import asyncio

logger = get_logger(__name__)


class UserService(BaseService):
    """
    Enterprise-grade user management service with comprehensive audit trail.

    Key features:
    1. Full audit trail for all user operations
    2. Comprehensive error handling with specific exceptions
    3. Security-focused operations with proper validation
    4. Performance monitoring and retry logic
    5. Rate limiting for sensitive operations
    6. Password policy enforcement
    7. Account lockout protection
    """

    # Security constants
    MAX_LOGIN_ATTEMPTS = 5
    LOCKOUT_DURATION_MINUTES = 30
    PASSWORD_MIN_LENGTH = 8
    PASSWORD_REQUIRE_SPECIAL = True
    PASSWORD_REQUIRE_NUMBER = True
    PASSWORD_REQUIRE_UPPERCASE = True

    # Rate limiting
    RATE_LIMIT_WINDOW_SECONDS = 60
    RATE_LIMIT_MAX_ATTEMPTS = 10

    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """
        Initialize user service with optional context.

        Args:
            session: Database session
            current_user_id: Current authenticated user
            request_id: Request ID for tracing
            session_id: Session ID for audit
        """
        super().__init__(session, current_user_id, request_id, session_id)
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.session_id = session_id
        self.log_context = LogContext(
            service="UserService",
            request_id=request_id,
            user_id=str(current_user_id) if current_user_id else None
        )

        # Initialize repositories for clean architecture
        self._user_repo = UserRepository(session) if session else None

        # Track rate limiting (already in BaseService)
        self._rate_limit_cache: Dict[str, List[datetime]] = {}

    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "UserService"

    async def _write_user_entity_audit(
        self,
        session: AsyncSession,
        user: Any,
        action: str,
        performed_by: Optional[UUID] = None
    ) -> None:
        """Write one row to user_audit_logs for Version History."""
        from uuid import uuid4
        from core_platform.entities.audit.core.user import UserAuditLog

        def _snapshot(u: Any) -> Dict[str, Any]:
            return {
                "id": str(u.id),
                "email": getattr(u, "email", None),
                "first_name": getattr(u, "first_name", None),
                "last_name": getattr(u, "last_name", None),
                "display_name": getattr(u, "display_name", None),
                "status": getattr(u, "status", None),
            }

        from core_platform.services.audit.entity_audit_writers import safe_audit_write
        audit = UserAuditLog(
            id=uuid4(),
            entity_id=user.id,
            action=action,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc),
            new_values=_snapshot(user),
            affected_user_id=user.id,
            affected_email=getattr(user, "email", None),
        )
        await safe_audit_write(session, audit)

    # ========================================================================
    # Clean Architecture Methods with ServiceResult
    # ========================================================================

    # # Removed log_timing decorator
    @audit_event(
        event_type="user.created",
        entity_type="user",
        extract_entity_id=lambda result: UUID(result.data["id"]) if result.data.get("id") else None,
        extract_payload=lambda args, kwargs, result: result.data,
        extract_account_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("account_id")) if kwargs.get("data", {}).get("account_id") else None,
        extract_actor_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("created_by")) if kwargs.get("data", {}).get("created_by") else None
    )
    async def create(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new user using clean architecture patterns.

        Args:
            data: Validated input data from router/contract

        Returns:
            ServiceResult with created user data
        """
        logger.info(
            "Creating user",
            extra={
                'email': data.get('email'),
                'account_id': data.get('account_id'),
                'operation': 'create_user'
            }
        )

        try:
            # Validate required fields
            if not data.get('email'):
                raise ValidationException("Email is required")
            if not data.get('first_name'):
                raise ValidationException("First name is required")
            if not data.get('last_name'):
                raise ValidationException("Last name is required")

            # Use session from service (clean architecture)
            # Always use self.session (injected by FastAPI dependency)
            session = self.session

            user, temp_password = await self.create_user(
                session=session,
                email=data['email'],
                first_name=data['first_name'],
                last_name=data['last_name'],
                password=data.get('password'),
                account_id=data.get('account_id'),
                workspace_ids=data.get('workspace_ids'),
                role_ids=data.get('role_ids'),  # Support multiple roles
                department_ids=data.get('department_ids'),  # Support multiple departments
                role_slug=data.get('role_slug'),  # Backward compatibility
                send_welcome_email=data.get('send_welcome_email', True),
                current_user_id=data.get('current_user_id') or self.current_user_id,
                request_id=data.get('request_id') or self.request_id,
                phone=data.get('phone'),
                timezone=data.get('timezone'),
                language=data.get('language')
            )

            user_data = {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "display_name": user.display_name,
                "status": user.status,
                "email_verified": user.email_verified,
                "created_at": user.created_at.isoformat() if user.created_at else None
            }

            if temp_password:
                user_data["temp_password"] = temp_password

            return ServiceResult.success_result(
                message="User created successfully",
                data={"user": user_data},
                metadata={"user_id": str(user.id), "temp_password_generated": temp_password is not None}
            )

        except ValidationException as e:
            logger.warning(
                f"User creation validation error: {e}",
                extra={
                    'email': data.get('email'),
                    'validation_error': str(e),
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )

        except DuplicateResourceException as e:
            logger.warning(f"Duplicate resource error: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["DUPLICATE_USER"],
                metadata={"duplicate_error": True}
            )

        except Exception as e:
            logger.error(f"Unexpected error creating user: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create user",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    # # Removed log_timing decorator
    async def get_by_id(self, user_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Get user by ID using clean architecture patterns.

        Args:
            user_id: User UUID

        Returns:
            ServiceResult with user data
        """
        logger.info(
            f"Retrieving user: {user_id}",
            extra={
                'user_id': str(user_id),
                'operation': 'get_user_by_id'
            }
        )

        try:
            user = await self.get_user_by_id(user_id, request_id=self.request_id)

            if not user:
                return ServiceResult.error_result(
                    message="User not found",
                    errors=["USER_NOT_FOUND"],
                    metadata={"user_id": str(user_id)}
                )

            user_data = {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "display_name": user.display_name,
                "status": user.status,
                "email_verified": user.email_verified,
                "avatar_url": user.avatar_url,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "updated_at": user.updated_at.isoformat() if user.updated_at else None
            }

            return ServiceResult.success_result(
                message="User retrieved successfully",
                data={"user": user_data},
                metadata={"user_id": str(user_id)}
            )

        except Exception as e:
            logger.error(f"Error retrieving user {user_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve user",
                errors=["SYSTEM_ERROR"],
                metadata={"user_id": str(user_id), "error_type": type(e).__name__}
            )

    # # Removed log_timing decorator
    @audit_event(
        event_type="user.updated",
        entity_type="user",
        extract_entity_id=lambda result: UUID(result.data["id"]) if result.data.get("id") else None,
        extract_payload=lambda args, kwargs, result: result.data,
        extract_actor_id=lambda args, kwargs: UUID(kwargs.get("data", {}).get("updated_by")) if kwargs.get("data", {}).get("updated_by") else None
    )
    async def update(self, user_id: UUID, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Update user using clean architecture patterns.

        Args:
            user_id: User UUID
            data: Validated update data from router/contract

        Returns:
            ServiceResult with updated user data
        """
        logger.info(
            f"Updating user: {user_id}",
            extra={
                'user_id': str(user_id),
                'operation': 'update_user'
            }
        )

        try:
            updated_user = await self.update_user(
                user_id=user_id,
                first_name=data.get('first_name'),
                last_name=data.get('last_name'),
                display_name=data.get('display_name'),
                avatar_url=data.get('avatar_url'),
                current_user_id=data.get('current_user_id') or self.current_user_id,
                request_id=data.get('request_id') or self.request_id
            )

            user_data = {
                "id": str(updated_user.id),
                "email": updated_user.email,
                "first_name": updated_user.first_name,
                "last_name": updated_user.last_name,
                "display_name": updated_user.display_name,
                "avatar_url": updated_user.avatar_url,
                "updated_at": updated_user.updated_at.isoformat() if updated_user.updated_at else None
            }

            return ServiceResult.success_result(
                message="User updated successfully",
                data={"user": user_data},
                metadata={
                    "user_id": str(user_id),
                    "fields_updated": [k for k in data.keys() if k not in ['current_user_id', 'request_id']]
                }
            )

        except ResourceNotFoundException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["USER_NOT_FOUND"],
                metadata={"user_id": str(user_id)}
            )

        except Exception as e:
            logger.error(f"Error updating user {user_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update user",
                errors=["SYSTEM_ERROR"],
                metadata={"user_id": str(user_id), "error_type": type(e).__name__}
            )

    # # Removed log_timing decorator
    async def authenticate(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Authenticate user using clean architecture patterns.

        Args:
            data: Login credentials (email, password, optional account_slug)

        Returns:
            ServiceResult with user data and account context
        """
        logger.info(
            "Authenticating user",
            extra={
                'email': data.get('email'),
                'account_slug': data.get('account_slug'),
                'operation': 'authenticate_user'
            }
        )

        try:
            if not data.get('email'):
                raise ValidationException("Email is required")
            if not data.get('password'):
                raise ValidationException("Password is required")

            user, account_id = await self.authenticate_user(
                email=data['email'],
                password=data['password'],
                account_slug=data.get('account_slug'),
                request_id=data.get('request_id') or self.request_id
            )

            user_data = {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "display_name": user.display_name,
                "status": user.status,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None
            }

            result_data = {
                "user": user_data,
                "account_id": str(account_id) if account_id else None
            }

            return ServiceResult.success_result(
                message="Authentication successful",
                data=result_data,
                metadata={"user_id": str(user.id), "authenticated": True}
            )

        except ValidationException as e:
            logger.warning(
                f"Authentication validation error: {e}",
                extra={
                    'email': data.get('email'),
                    'validation_error': str(e),
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )

        except AuthenticationException as e:
            logger.warning(f"Authentication failed: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["AUTHENTICATION_FAILED"],
                metadata={"authentication_error": True}
            )

        except RateLimitException as e:
            logger.warning(f"Rate limit exceeded: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["RATE_LIMIT_EXCEEDED"],
                metadata={"rate_limit_error": True}
            )

        except Exception as e:
            logger.error(f"Unexpected error during authentication: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Authentication failed",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    # # Removed log_timing decorator
    async def search(self, filters: Optional[Dict[str, Any]] = None) -> ServiceResult[Dict[str, Any]]:
        """
        Search users using clean architecture patterns.

        Args:
            filters: Search filters (search term, account_id, status, etc.)

        Returns:
            ServiceResult with list of users
        """
        logger.info(
            "Searching users",
            extra={
                'filters': filters,
                'operation': 'search_users'
            }
        )

        try:
            filters = filters or {}
            users, total_count, total_pages = await self.search_users(
                search=filters.get('search'),
                account_id=filters.get('account_id'),
                workspace_id=filters.get('workspace_id'),
                status=filters.get('status'),
                page=filters.get('page', 1),
                page_size=filters.get('page_size', 20),
                request_id=self.request_id
            )

            users_data = []
            for user in users:
                users_data.append({
                    "id": str(user.id),
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "display_name": user.display_name,
                    "status": user.status,
                    "created_at": user.created_at.isoformat() if user.created_at else None
                })

            return ServiceResult.success_result(
                message="Users retrieved successfully",
                data={
                    "users": users_data,
                    "total_count": total_count,
                    "total_pages": total_pages,
                    "current_page": filters.get('page', 1)
                },
                metadata={
                    "filters_applied": list(filters.keys())
                }
            )

        except Exception as e:
            logger.error(f"Error searching users: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to search users",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    # ========================================================================
    # Original Methods (kept for backward compatibility)
    # ========================================================================

    # REMOVED: _async_audit_log method (deprecated AuditService)
    # Audit events are now handled via @audit_event decorator from core_platform.services.audit

    def _check_rate_limit_internal(self, key: str) -> bool:
        """
        Check if an operation is rate limited.

        Returns:
            True if within rate limit, False if exceeded
        """
        now = datetime.now(timezone.utc)
        window_start = now - timedelta(seconds=self.RATE_LIMIT_WINDOW_SECONDS)

        if key not in self._rate_limit_cache:
            self._rate_limit_cache[key] = []

        # Clean old entries
        self._rate_limit_cache[key] = [
            t for t in self._rate_limit_cache[key]
            if t > window_start
        ]

        # Check limit
        if len(self._rate_limit_cache[key]) >= self.RATE_LIMIT_MAX_ATTEMPTS:
            return False

        # Add current attempt
        self._rate_limit_cache[key].append(now)
        return True

    def _validate_password_strength(self, password: str) -> List[str]:
        """
        Validate password against security policy.

        Returns:
            List of validation errors (empty if valid)
        """
        errors = []

        if len(password) < self.PASSWORD_MIN_LENGTH:
            errors.append(f"Password must be at least {self.PASSWORD_MIN_LENGTH} characters")

        if self.PASSWORD_REQUIRE_UPPERCASE and not re.search(r'[A-Z]', password):
            errors.append("Password must contain at least one uppercase letter")

        if self.PASSWORD_REQUIRE_NUMBER and not re.search(r'\d', password):
            errors.append("Password must contain at least one number")

        if self.PASSWORD_REQUIRE_SPECIAL and not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            errors.append("Password must contain at least one special character")

        # Check for common patterns
        if password.lower() in ['password', '12345678', 'qwerty', 'admin']:
            errors.append("Password is too common")

        return errors

    def _generate_temporary_password(self) -> str:
        """
        Generate a secure temporary password.
        """
        # Use secrets for cryptographically secure randomness
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        password = ''.join(secrets.choice(alphabet) for _ in range(16))

        # Ensure it meets requirements
        password = (
            secrets.choice(string.ascii_uppercase) +
            secrets.choice(string.ascii_lowercase) +
            secrets.choice(string.digits) +
            secrets.choice("!@#$%^&*") +
            password
        )[:16]

        return password

    # ---------- User Creation ----------

    # # Removed log_timing decorator
    async def create_user(
        self,
        session: AsyncSession,  # Required session parameter
        *,
        email: str,
        first_name: str,
        last_name: str,
        password: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_ids: Optional[List[UUID]] = None,
        default_workspace_id: Optional[UUID] = None,
        role_ids: Optional[List[UUID]] = None,  # Support multiple roles
        department_ids: Optional[List[UUID]] = None,  # Support multiple departments
        role_slug: Optional[str] = None,  # Deprecated - kept for backward compatibility
        send_welcome_email: bool = True,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        phone: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,  # For SSO/external auth metadata
    ) -> Tuple[User, Optional[str]]:
        """
        Create a new user with optional account/workspace memberships.

        Args:
            email: User email (must be unique)
            first_name: User first name
            last_name: User last name
            password: Optional password (generates temp if not provided)
            account_id: Account to add user to
            workspace_ids: Workspaces to add user to
            role_ids: List of role IDs to assign (many-to-many)
            department_ids: List of department IDs to assign (many-to-many)
            role_slug: Role to assign (deprecated - use role_ids)
            send_welcome_email: Send welcome email with credentials
            current_user_id: User creating this user
            request_id: Request ID for tracing
            phone: Optional phone number
            timezone: Optional timezone
            language: Optional language preference

        Returns:
            Tuple of (created user, temporary password if generated)
        """
        with self.log_context:
            logger.info(
                f"Creating user: {email}",
                extra={
                    'email': email,
                    'account_id': str(account_id) if account_id else None,
                    'workspace_count': len(workspace_ids) if workspace_ids else 0,
                    'role': role_slug or 'user',
                    'created_by': str(current_user_id) if current_user_id else 'system'
                }
            )

            # Comprehensive input validation
            try:
                # Email / identifier validation
                if not email:
                    raise ValidationException("Email or user ID is required")

                email = email.lower().strip()
                email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

                if not re.match(email_pattern, email):
                    # Identifier is not an email — optionally resolve via LDAP when enabled.
                    # If LDAP is disabled or resolution fails, we still proceed using the identifier as-is.
                    from core_platform.config import settings as _settings

                    resolved = None
                    if getattr(_settings, "LDAP_AUTH_ENABLED", False):
                        from core_platform.services import ldap_service as _ldap_svc

                        logger.info(
                            "[UserService] Identifier '%s' is not an email — optionally resolving via LDAP",
                            email,
                        )
                        try:
                            resolve_fn = getattr(_ldap_svc, "resolve_identifier", None)
                            if callable(resolve_fn):
                                resolved = await asyncio.to_thread(resolve_fn, email)
                            if not (resolved and resolved.get("email")):
                                resolved = await asyncio.to_thread(
                                    _ldap_svc.verify_credentials, email, ""
                                )
                        except Exception as e:
                            logger.debug(
                                "[UserService] LDAP resolution skipped or failed: %s",
                                e,
                            )
                    if resolved and resolved.get("email"):
                        resolved_email = resolved["email"].lower().strip()
                        logger.info(
                            "[UserService] LDAP resolved '%s' → '%s'", email, resolved_email
                        )
                        email = resolved_email
                    # else: keep email as the provided identifier (already lower().strip())

                # Name validation
                if not first_name or not first_name.strip():
                    raise ValidationException("First name is required")
                if not last_name or not last_name.strip():
                    raise ValidationException("Last name is required")

                first_name = first_name.strip()
                last_name = last_name.strip()

                # Check for potentially malicious input
                if len(first_name) > 100 or len(last_name) > 100:
                    raise ValidationException("Name too long (max 100 characters)")

                # Password validation if provided
                if password:
                    password_errors = self._validate_password_strength(password)
                    if password_errors:
                        raise ValidationException(f"Password validation failed: {'; '.join(password_errors)}")

            except ValidationException:
                raise
            except Exception as e:
                logger.error(f"Unexpected error in input validation: {e}", exc_info=True)
                raise ValidationException(f"Input validation failed: {str(e)}")

            # Use the provided session directly
            user_repo = UserRepository(session)
            account_membership_repo = AccountMembershipRepository(session)
            workspace_membership_repo = WorkspaceMembershipRepository(session)
            department_membership_repo = DepartmentMembershipRepository(session)
            user_role_repo = UserRoleRepository(
                session,
                current_user_id=current_user_id,
                request_id=request_id
            )
            # REMOVED: audit_service = AuditService(session) - deprecated, use @audit_event decorator

            try:
                # Check for duplicate email with detailed logging
                existing = await user_repo.get_by_email(email)
                if existing:
                    logger.warning(
                        f"Duplicate email attempted: {email}",
                        extra={
                            'existing_user_id': str(existing.id),
                            'existing_status': existing.status,
                            'attempted_by': str(current_user_id) if current_user_id else 'system'
                        }
                    )

                    # Check if it's a soft-deleted user
                    if hasattr(existing, 'deleted_at') and existing.deleted_at:
                        error_msg = f"User with email '{email}' previously existed (archived)"
                    else:
                        error_msg = f"User with email '{email}' already exists"

                    raise DuplicateResourceException(error_msg)

                # Generate temporary password if needed
                temp_password = None
                if not password:
                    temp_password = self._generate_temporary_password()
                    password = temp_password
                    logger.info(
                        "Generated temporary password for new user",
                        extra={'email': email, 'temp_password_generated': True}
                    )

                # Hash the password with salt
                try:
                    password_hash = hash_password(password)
                except Exception as e:
                    logger.error(f"Failed to hash password: {e}", exc_info=True)
                    raise DatabaseException("Failed to process password")

                # Create user directly (transaction handled externally)
                # Note: phone, timezone, language fields are not in User entity - store in metadata if needed
                user_metadata = {
                    'created_via': 'UserService',
                    'temp_password': temp_password is not None,
                    'initial_roles_count': len(role_ids) if role_ids else 0,
                    'initial_departments_count': len(department_ids) if department_ids else 0
                }

                # Add optional fields to metadata if provided
                if phone:
                    user_metadata['phone'] = phone
                if timezone:
                    user_metadata['timezone'] = timezone
                if language:
                    user_metadata['language'] = language

                # Merge external settings (e.g., SSO claims) into metadata
                if settings:
                    user_metadata.update(settings)

                user = await user_repo.create(
                    email=email.lower(),
                    first_name=first_name,
                    last_name=last_name,
                    display_name=f"{first_name} {last_name}",
                    password_hash=password_hash,
                    status="active",  # Use lowercase status
                    email_verified=False,
                    created_by=current_user_id,
                    updated_by=current_user_id,
                    settings=user_metadata  # User.settings is JSONB field
                )

                # REMOVED: Async audit log (deprecated AuditService)
                # Audit events are handled by @audit_event decorator on create() method

                logger.info(
                    f"User created successfully: {email}",
                    extra={
                        'user_id': str(user.id),
                        'account_id': str(account_id) if account_id else None,
                        'temp_password': temp_password is not None
                    }
                )

                # Add account membership if specified
                if account_id:
                    try:
                        membership = await account_membership_repo.create(
                            account_id=account_id,
                            user_id=user.id,
                            status="active",  # Use lowercase status
                            created_by=current_user_id,
                            updated_by=current_user_id
                        )

                        logger.debug(
                            f"Added user to account",
                            extra={
                                'user_id': str(user.id),
                                'account_id': str(account_id),
                                'membership_id': str(membership.id)
                            }
                        )

                        # REMOVED: Async audit log (deprecated AuditService)
                        # Audit events are handled by @audit_event decorator on create() method

                    except Exception as e:
                        logger.error(
                            f"Failed to add user to account: {e}",
                            extra={'user_id': str(user.id), 'account_id': str(account_id)},
                            exc_info=True
                        )
                        raise DatabaseException(f"Failed to add user to account: {str(e)}")

                # Assign roles if specified (multiple roles support)
                # NOTE: Role and department assignments via dedicated endpoints for consistency
                # - Roles: POST /user-roles/assign
                # - Departments: POST /department-memberships/departments/{id}/members
                if role_ids:
                    logger.info(f"Role assignment deferred - use POST /user-roles/assign (count: {len(role_ids)})")

                if role_slug:
                    logger.info(f"Role slug assignment deferred - use POST /user-roles/assign")

                if department_ids:
                    logger.info(f"Department assignment deferred - use membership endpoints (count: {len(department_ids)})")

                # Add workspace memberships
                if workspace_ids:
                    for workspace_id in workspace_ids:
                        await workspace_membership_repo.add_user_to_workspace(
                            workspace_id=workspace_id,
                            user_id=user.id
                        )
                        logger.debug(f"Added user to workspace {workspace_id}")

                # Send welcome email if requested
                if send_welcome_email:
                    await self._send_welcome_email(
                        user=user,
                        temp_password=temp_password
                    )

                # Write to entity audit table (user_audit_logs) for Version History
                try:
                    await self._write_user_entity_audit(
                        session=session,
                        user=user,
                        action="create",
                        performed_by=current_user_id
                    )
                except Exception as e:
                    logger.warning(f"Entity audit write failed (user still created): {e}", exc_info=True)

                return user, temp_password

            except IntegrityError as e:
                logger.error(
                    f"Database integrity error creating user",
                    extra={'email': email, 'error': str(e)},
                    exc_info=True
                )

                # Check specific constraint violations
                if 'unique' in str(e).lower():
                    raise DuplicateResourceException(f"User with email '{email}' already exists")
                elif 'foreign key' in str(e).lower():
                    raise ValidationException("Invalid account or workspace reference")
                else:
                    raise DatabaseException(f"Database constraint violation: {str(e)}")

            except DuplicateResourceException:
                raise

            except ValidationException:
                raise

            except Exception as e:
                logger.error(
                    f"Unexpected error creating user",
                    extra={'email': email, 'error': str(e)},
                    exc_info=True
                )
                raise DatabaseException(f"Failed to create user: {str(e)}")

    # ---------- User Authentication ----------

    # # Removed log_timing decorator
    async def authenticate_user(
        self,
        *,
        email: str,
        password: str,
        account_slug: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Tuple[ Optional[UUID]]:
        """
        Authenticate a user with email and password.

        Args:
            email: User email
            password: User password
            account_slug: Optional account context for login
            request_id: Request ID for tracing

        Returns:
            Tuple of (authenticated user, account_id if provided)
        """
        with self.log_context:
            logger.info(
                f"Authentication attempt for: {email}",
                extra={
                    'email': email,
                    'account_slug': account_slug,
                    'request_id': request_id or self.request_id
                }
            )

            # Check rate limiting
            rate_limit_key = f"auth:{email}"
            if not self._check_rate_limit_internal(rate_limit_key):
                logger.warning(
                    f"Rate limit exceeded for authentication",
                    extra={'email': email, 'key': rate_limit_key}
                )
                raise RateLimitException("Too many authentication attempts. Please try again later.")

            # Use injected session (clean architecture)
            user_repo = UserRepository(self.session)
            # REMOVED: audit_service - deprecated, authentication events should use @audit_event decorator

            # Get user by email
            user = await user_repo.get_by_email(email)
            if not user:
                logger.warning(
                    f"Authentication failed: user not found",
                    extra={'email': email, 'reason': 'user_not_found'}
                )

                # REMOVED: Audit log (deprecated AuditService)
                # Authentication events should use @audit_event decorator

                raise AuthenticationException("Invalid email or password")

            # Check account lockout
            if hasattr(user, 'locked_until') and user.locked_until:
                if user.locked_until > datetime.now(timezone.utc):
                    logger.warning(
                        f"Authentication failed: account locked",
                        extra={
                            'email': email,
                            'user_id': str(user.id),
                            'locked_until': user.locked_until.isoformat()
                        }
                    )

                    # REMOVED: Audit log (deprecated AuditService)

                    raise AuthenticationException("Account is temporarily locked due to multiple failed login attempts")

            # Check password
            if not user.password_hash or not verify_password(password, user.password_hash):
                logger.warning(
                    f"Authentication failed: invalid password",
                    extra={
                        'email': email,
                        'user_id': str(user.id),
                        'reason': 'invalid_password'
                    }
                )

                # Track failed attempts
                failed_attempts = getattr(user, 'failed_login_attempts', 0) + 1

                # Update failed attempts and potentially lock account
                update_data = {'failed_login_attempts': failed_attempts}
                if failed_attempts >= self.MAX_LOGIN_ATTEMPTS:
                    lockout_until = datetime.now(timezone.utc) + timedelta(minutes=self.LOCKOUT_DURATION_MINUTES)
                    update_data['locked_until'] = lockout_until

                    logger.warning(
                        f"Account locked due to {failed_attempts} failed attempts",
                        extra={'email': email, 'user_id': str(user.id)}
                    )

                await user_repo.update_by_id(user.id, **update_data)

                # REMOVED: Audit log (deprecated AuditService)

                raise AuthenticationException("Invalid email or password")

            # Check user status
            if user.status != UserStatus.ACTIVE.value:
                logger.warning(
                    f"Authentication failed: user not active",
                    extra={
                        'email': email,
                        'user_id': str(user.id),
                        'status': user.status
                    }
                )

                # REMOVED: Audit log (deprecated AuditService)

                if user.status == UserStatus.SUSPENDED.value:
                    raise AuthenticationException("User account is suspended")
                elif user.status == UserStatus.INACTIVE.value:
                    raise AuthenticationException("User account is inactive")
                else:
                    raise AuthenticationException("User account is not active")

            # Get account context if provided
            account_id = None
            if account_slug:
                from .account_service import AccountService
                account_service = AccountService()

                account = await account_service.get_by_slug(
                    slug=account_slug,
                    request_id=request_id
                )
                if account:
                    # Check if user is member of this account
                    account_membership_repo = AccountMembershipRepository(self.session)
                    membership = await account_membership_repo.find_one(
                        account_id=account.id,
                        user_id=user.id
                    )
                    if membership:
                        account_id = account.id
                    else:
                        logger.warning(f"User {email} not member of account {account_slug}")
                        raise AuthenticationException("User is not a member of this account")

            # Reset failed attempts on successful auth
            update_data = {
                'last_login_at': datetime.now(timezone.utc),
                'failed_login_attempts': 0,
                'locked_until': None
            }

            await user_repo.update_by_id(user.id, **update_data)

            # REMOVED: Audit successful login (deprecated AuditService)
            # Authentication events should use @audit_event decorator

            logger.info(
                f"User authenticated successfully",
                extra={
                    'email': email,
                    'user_id': str(user.id),
                    'account_id': str(account_id) if account_id else None,
                    'session_duration': None  # Will be set on logout
                }
            )

            return user, account_id

    # ---------- User Updates ----------

    async def update_user_profile(
        self,
        *,
        user_id: UUID,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        display_name: Optional[str] = None,
        avatar_url: Optional[str] = None,
        phone: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> User:
        """
        Update user profile information (basic fields only).
        Used when users update their own profile.

        Args:
            user_id: User to update
            first_name: New first name
            last_name: New last name
            display_name: New display name
            avatar_url: New avatar URL
            phone: New phone number
            timezone: New timezone
            language: New language preference
            current_user_id: User performing update
            request_id: Request ID for tracing

        Returns:
            Updated user
        """
        with LogContext(request_id=request_id):
            logger.info(
                "Updating user profile",
                extra={'user_id': str(user_id)}
            )

            # Use injected session (clean architecture)
            user_repo = UserRepository(self.session)

            # Get existing user
            user = await user_repo.get_by_id(user_id)
            if not user:
                raise ResourceNotFoundException(f"User {user_id} not found")

            # Build update data
            update_data = {}
            if first_name is not None:
                update_data['first_name'] = first_name
            if last_name is not None:
                update_data['last_name'] = last_name
            if display_name is not None:
                update_data['display_name'] = display_name
            if avatar_url is not None:
                update_data['avatar_url'] = avatar_url
            if phone is not None:
                update_data['phone'] = phone
            if timezone is not None:
                update_data['timezone'] = timezone
            if language is not None:
                update_data['language'] = language

            if update_data:
                update_data['updated_by'] = current_user_id
                user = await user_repo.update_by_id(user_id, **update_data)

                logger.info(
                    f"Updated user profile: {user_id}",
                    extra={
                        'user_id': str(user_id),
                        'fields_updated': list(update_data.keys())
                    }
                )

            return user

    async def _cascade_disable_user_for_account(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
    ) -> None:
        """End RoleMap validity and suspend dept/workspace memberships for this account."""
        from datetime import timezone as dt_timezone

        now = datetime.now(dt_timezone.utc)

        await self.session.execute(
            update(RoleMap)
            .where(
                and_(
                    RoleMap.user_id == user_id,
                    RoleMap.account_id == account_id,
                    RoleMap.deleted_at.is_(None),
                    or_(RoleMap.valid_to.is_(None), RoleMap.valid_to > now),
                )
            )
            .values(valid_to=now, updated_at=now)
        )

        am_repo = AccountMembershipRepository(self.session)
        acct_m = await am_repo.get(account_id, user_id)
        if acct_m and acct_m.status == "active":
            await am_repo.update_by_id(acct_m.id, status="suspended")

        ws_result = await self.session.execute(
            select(Workspace.id).where(Workspace.account_id == account_id)
        )
        ws_ids = [row[0] for row in ws_result.all()]
        if ws_ids:
            await self.session.execute(
                update(WorkspaceMembership)
                .where(
                    and_(
                        WorkspaceMembership.user_id == user_id,
                        WorkspaceMembership.workspace_id.in_(ws_ids),
                        WorkspaceMembership.status == "active",
                    )
                )
                .values(status="suspended", updated_at=now)
            )

        dept_subq = (
            select(Department.id)
            .join(Workspace, Workspace.id == Department.workspace_id)
            .where(Workspace.account_id == account_id)
        )
        await self.session.execute(
            update(DepartmentMembership)
            .where(
                and_(
                    DepartmentMembership.user_id == user_id,
                    DepartmentMembership.department_id.in_(dept_subq),
                    DepartmentMembership.status == "active",
                )
            )
            .values(status="inactive", updated_at=now)
        )

        logger.info(
            "Cascade disable completed for user in account",
            extra={"user_id": str(user_id), "account_id": str(account_id)},
        )

    # # Removed log_timing decorator
    @with_retry(max_attempts=3)
    async def update_user(
        self,
        *,
        user_id: UUID,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        display_name: Optional[str] = None,
        avatar_url: Optional[str] = None,
        phone: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None,
        is_active: Optional[bool] = None,
        # Membership updates (accepted but ignored for now - will be handled separately)
        role_ids: Optional[List[UUID]] = None,
        department_ids: Optional[List[UUID]] = None,
        workspace_ids: Optional[List[UUID]] = None,
        default_workspace_id: Optional[UUID] = None,
        # Context for auditing
        account_id: Optional[UUID] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> User:
        """
        Update user profile information (admin function).

        Note: Membership sync (role_ids, department_ids, workspace_ids) is deferred.
        Use dedicated membership endpoints for now.

        Args:
            user_id: User to update
            first_name: New first name
            last_name: New last name
            display_name: New display name
            avatar_url: New avatar URL
            phone: New phone number
            timezone: New timezone
            language: New language preference
            current_user_id: User performing update
            request_id: Request ID for tracing

        Returns:
            Updated user
        """
        with LogContext(request_id=request_id):
            logger.info(
                "Updating user (admin)",
                extra={'user_id': str(user_id)}
            )

            # Use injected session (clean architecture)
            user_repo = UserRepository(self.session)

            # Get existing user
            user = await user_repo.get_by_id(user_id)
            if not user:
                raise ResourceNotFoundException(f"User {user_id} not found")

            # Build update data (basic fields only for now)
            update_data = {}
            if first_name is not None:
                update_data['first_name'] = first_name
            if last_name is not None:
                update_data['last_name'] = last_name
            if display_name is not None:
                update_data['display_name'] = display_name
            if avatar_url is not None:
                update_data['avatar_url'] = avatar_url
            if phone is not None:
                update_data['phone'] = phone
            if timezone is not None:
                update_data['timezone'] = timezone
            if language is not None:
                update_data['language'] = language

            status_changed_to_inactive = False
            if is_active is not None:
                new_status = UserStatus.ACTIVE.value if is_active else UserStatus.INACTIVE.value
                if user.status != new_status:
                    update_data['status'] = new_status
                    if is_active is False and account_id:
                        status_changed_to_inactive = True

            if update_data:
                update_data['updated_by'] = current_user_id
                user = await user_repo.update_by_id(user_id, **update_data)

                logger.info(
                    f"Updated user: {user_id}",
                    extra={
                        'user_id': str(user_id),
                        'fields_updated': list(update_data.keys())
                    }
                )

            if status_changed_to_inactive and account_id:
                await self._cascade_disable_user_for_account(user_id=user_id, account_id=account_id)

            # NOTE: Role, department, and workspace assignments handled via dedicated endpoints
            # This keeps the pattern consistent across all membership types:
            # - Roles: POST /user-roles/assign, DELETE /user-roles/remove
            # - Departments: POST /department-memberships/departments/{id}/members
            # - Workspaces: POST /workspace-memberships/workspaces/{id}/members
            # - Account: POST /account-memberships/accounts/{id}/members
            if role_ids is not None or department_ids is not None or workspace_ids is not None:
                logger.info(
                    "Membership assignments deferred - use dedicated endpoints for consistency",
                    extra={
                        'user_id': str(user_id),
                        'role_ids_count': len(role_ids) if role_ids else 0,
                        'department_ids_count': len(department_ids) if department_ids else 0,
                        'workspace_ids_count': len(workspace_ids) if workspace_ids else 0
                    }
                )

            # Write to entity audit table (user_audit_logs) for Version History
            try:
                await self._write_user_entity_audit(
                    session=self.session,
                    user=user,
                    action="update",
                    performed_by=current_user_id
                )
            except Exception as e:
                logger.warning(f"Entity audit write failed (update still succeeded): {e}", exc_info=True)

            return user

    async def delete_user(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ):
        """
        Disable the user (prefer over hard delete). Aligns DELETE /users/{id} with product policy.
        """
        return await self.update_user(
            user_id=user_id,
            is_active=False,
            account_id=account_id,
            current_user_id=current_user_id,
            request_id=request_id,
        )

    # # Removed log_timing decorator
    async def change_password(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
        request_id: Optional[str] = None,
    ) -> bool:
        """
        Change user password.

        Args:
            user_id: User changing password
            current_password: Current password for verification
            new_password: New password to set
            request_id: Request ID for tracing

        Returns:
            True if password changed successfully
        """
        with LogContext(request_id=request_id):
            logger.info(
                "Changing user password",
                extra={'user_id': str(user_id)}
            )

            # Use injected session (clean architecture)
            user_repo = UserRepository(self.session)

            # Get user
            user = await user_repo.get_by_id(user_id)
            if not user:
                raise ResourceNotFoundException(f"User {user_id} not found")

            # Verify current password
            if not user.password_hash or not verify_password(current_password, user.password_hash):
                logger.warning(f"Password change failed: invalid current password for user {user_id}")
                raise AuthenticationException("Current password is incorrect")

            # Hash new password
            new_password_hash = hash_password(new_password)

            # Update password
            await user_repo.update_by_id(
                user_id,
                password_hash=new_password_hash,
                updated_by=user_id
            )

            # Emit audit event (account_id from user's first non-deleted account membership)
            account_id_for_audit = next(
                (m.account_id for m in (user.account_memberships or []) if getattr(m, "deleted_at", None) is None),
                None,
            )
            if account_id_for_audit:
                try:
                    event_service = EventStoreService(self.session)
                    await event_service.store_event(
                        event_type="user.password_changed",
                        entity_type="user",
                        entity_id=user_id,
                        account_id=account_id_for_audit,
                        payload={
                            "user_id": str(user_id),
                            "email": user.email,
                            "changed_by_self": True
                        },
                        actor_id=user_id,
                        metadata={"request_id": request_id} if request_id else None
                    )
                except Exception as e:
                    logger.warning(f"Failed to emit audit event for password change: {e}")

            logger.info(
                f"Password changed for user: {user_id}",
                extra={'user_id': str(user_id)}
            )

            return True

    async def change_user_password(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        new_password: str,
        request_id: Optional[str] = None,
    ) -> bool:
        """
        Admin set user password (no current password check).
        Caller must have user.password permission; account_id is used to ensure user belongs to account.
        """
        with LogContext(request_id=request_id):
            user_repo = UserRepository(self.session)
            membership_repo = AccountMembershipRepository(self.session)
            user = await user_repo.get_by_id(user_id)
            if not user:
                raise ResourceNotFoundException(f"User {user_id} not found")
            membership = await membership_repo.get(account_id, user_id)
            if not membership:
                raise UnauthorizedException("User does not belong to this account")

            password_errors = self._validate_password_strength(new_password)
            if password_errors:
                raise ValidationException("; ".join(password_errors))

            new_password_hash = hash_password(new_password)
            await user_repo.update_by_id(
                user_id,
                password_hash=new_password_hash,
                updated_by=user_id,
            )
            try:
                event_service = EventStoreService(self.session)
                await event_service.store_event(
                    event_type="user.password_changed",
                    entity_type="user",
                    entity_id=user_id,
                    account_id=account_id,
                    payload={"user_id": str(user_id), "email": user.email, "changed_by_admin": True},
                    actor_id=user_id,
                    metadata={"request_id": request_id} if request_id else None,
                )
            except Exception as e:
                logger.warning(f"Failed to emit audit event for admin password change: {e}")
            logger.info("Admin password set for user: %s", user_id)
            return True

    async def change_own_password(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
        request_id: Optional[str] = None,
    ) -> bool:
        """Change own password (verifies current password). Delegates to change_password."""
        return await self.change_password(
            user_id=user_id,
            current_password=current_password,
            new_password=new_password,
            request_id=request_id,
        )

    # ---------- User Queries ----------

    # # Removed log_timing decorator
    async def get_user_by_email(
        self,
        *,
        email: str,
        request_id: Optional[str] = None,
    ) -> Optional[User]:
        """
        Get user by email address.

        Args:
            email: User email
            request_id: Request ID for tracing

        Returns:
            User or None
        """
        with LogContext(request_id=request_id):
            logger.debug(f"Getting user by email: {email}")

            # Use injected session (clean architecture)
            user_repo = UserRepository(self.session)
            return await user_repo.get_by_email(email)

    # # Removed log_timing decorator
    async def get_user_by_id(
        self,
        user_id: UUID,
        *,
        request_id: Optional[str] = None,
    ) -> Optional[User]:
        """
        Get user by ID.

        Args:
            user_id: User ID
            request_id: Request ID for tracing

        Returns:
            User or None
        """
        with LogContext(request_id=request_id):
            logger.debug(f"Getting user by ID: {user_id}")

            # Use injected session (clean architecture)
            user_repo = UserRepository(self.session)
            return await user_repo.get_by_id(user_id)

    # # Removed log_timing decorator
    async def search_users(
        self,
        *,
        search: Optional[str] = None,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        status: Optional[UserStatus] = None,
        page: int = 1,
        page_size: int = 20,
        request_id: Optional[str] = None,
    ) -> Tuple[ int, int]:
        """
        Search users with filters.

        Args:
            search: Search term for name/email
            account_id: Filter by account
            workspace_id: Filter by workspace
            status: Filter by status
            page: Page number
            page_size: Items per page
            request_id: Request ID for tracing

        Returns:
            Tuple of (users, total count, total pages)
        """
        with LogContext(request_id=request_id):
            logger.debug(
                "Searching users",
                extra={
                    'search': search,
                    'account_id': str(account_id) if account_id else None,
                    'workspace_id': str(workspace_id) if workspace_id else None,
                    'page': page
                }
            )

            # Use injected session (clean architecture)
            user_repo = UserRepository(self.session)

            return await user_repo.search_users(
                search=search,
                status=status,
                page=page,
                page_size=page_size
            )

    # ---------- User Management Methods ----------

    # # Removed log_timing decorator
    async def list_users(
        self,
        account_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        role: Optional[str] = None,
        status: Optional[str] = None,
        workspace_id: Optional[UUID] = None,
        current_workspace_id: Optional[UUID] = None,  # Current user's workspace
        request_id: Optional[str] = None,
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List users for an account with pagination and filtering.

        Args:
            account_id: Account ID
            limit: Number of items per page
            offset: Number of items to skip
            search: Search by name or email
            role: Filter by role
            status: Filter by status
            workspace_id: Filter by workspace
            request_id: Request ID for tracing

        Returns:
            ServiceResult with paginated user list
        """
        logger.info(
            f"[LIST_USERS] Listing users for account: {account_id}, limit: {limit}, offset: {offset}",
            extra={
                'account_id': str(account_id),
                'limit': limit,
                'offset': offset,
                'search': search,
                'role': role,
                'status': status,
                'workspace_id': workspace_id,
                'operation': 'list_users'
            }
        )

        try:
            with LogContext(request_id=request_id):
                # Use injected session (clean architecture)
                user_repo = UserRepository(self.session)

                # Calculate page from offset and limit
                page = (offset // limit) + 1 if limit > 0 else 1

                # Get paginated users with filters using established pattern
                users, total, total_pages = await user_repo.find_by_account_with_pagination(
                    account_id=account_id,
                    page=page,
                    page_size=limit,
                    search=search,
                    status=status,
                    workspace_id=workspace_id
                )

                logger.info(f"[LIST_USERS] Query returned {len(users)} users, total: {total}")

                # Convert users to dict format with account_id
                # Use workspace_id from filter if provided, otherwise use current user's workspace
                display_workspace_id = workspace_id or current_workspace_id

                # Get services to fetch user roles and departments
                user_role_service = UserRoleService(self.session)
                department_service = DepartmentService(self.session)

                user_list = []
                for user in users:
                    # Get user's roles
                    user_roles_result = await user_role_service.get_user_roles(
                        user_id=user.id,
                        account_id=account_id
                    )

                    roles = []
                    if user_roles_result.success and user_roles_result.data and isinstance(user_roles_result.data, dict):
                        # Extract roles array from the data dictionary
                        roles_list = user_roles_result.data.get("roles", [])
                        for role_data in roles_list:
                            # Handle both dict and string formats
                            if isinstance(role_data, dict):
                                roles.append({
                                    "id": str(role_data.get("role_id", "")),
                                    "name": role_data.get("role_name", ""),
                                    "description": role_data.get("description", ""),  # Fixed: was "role_description"
                                    "assigned_at": role_data.get("assigned_at")
                                })
                            elif isinstance(role_data, str):
                                # If it's just a role name string
                                roles.append({
                                    "id": "",
                                    "name": role_data,
                                    "description": "",
                                    "assigned_at": None
                                })

                    # Get user's departments from loaded memberships
                    departments = []
                    try:
                        if hasattr(user, 'department_memberships') and user.department_memberships:
                            for dm in user.department_memberships:
                                if hasattr(dm, 'department') and dm.department:
                                    departments.append({
                                        'id': str(dm.department.id),
                                        'name': dm.department.name,
                                        'code': dm.department.code
                                    })
                    except Exception:
                        departments = []

                    # Build lightweight response for list view
                    user_data = {
                        "id": str(user.id),
                        "email": user.email,
                        "first_name": user.first_name,
                        "last_name": user.last_name,
                        "is_active": user.status == "active",
                        "is_verified": user.email_verified,
                        "roles": roles,  # Platform roles
                        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                        "created_at": user.created_at.isoformat() if user.created_at else None,
                        # Optional fields for extended display
                        "account_id": str(account_id),
                    }
                    user_list.append(user_data)

                # Return after processing ALL users (not inside the loop)
                return ServiceResult.success_result(
                    message=f"Found {len(user_list)} users",
                        data={
                            "items": user_list,
                            "total": total
                        },
                        metadata={
                            "account_id": str(account_id),
                            "pagination": {
                                "limit": limit,
                                "offset": offset,
                                "total": total
                            }
                        }
                    )

        except Exception as e:
            logger.error(f"Error listing users: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list users",
                errors=["LIST_USERS_ERROR"],
                metadata={"account_id": str(account_id)}
            )

    # # Removed log_timing decorator
    @with_retry(max_attempts=3)
    # ---------- Batch Operations ----------

    async def get_users_batch(self, user_ids: List[UUID]) -> ServiceResult[Dict[UUID, Dict[str, Any]]]:
        """
        Batch fetch users by IDs for efficient enrichment operations.

        Args:
            user_ids: List of user IDs to fetch

        Returns:
            ServiceResult with dictionary mapping user ID to user data
        """
        if not user_ids:
            return ServiceResult.success_result(data={}, message="No users requested")

        try:
            logger.info(f"Batch fetching {len(user_ids)} users")

            # Use repository for batch fetch (clean architecture)
            user_repo = self._user_repo or UserRepository(self.session)
            users = await user_repo.get_many_by_ids(user_ids)

            # Convert to dictionary with user data
            users_dict = {}
            for user in users:
                users_dict[user.id] = {
                    'id': user.id,
                    'email': user.email,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'full_name': user.full_name,  # Computed property
                    'display_name': user.display_name,  # Computed property
                    'status': user.status
                }

            logger.info(f"Successfully fetched {len(users_dict)} users out of {len(user_ids)} requested")

            return ServiceResult.success_result(
                message=f"Successfully fetched {len(users_dict)} users",
                data=users_dict
            )

        except Exception as e:
            logger.error(f"Error in batch user fetch: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to fetch users",
                errors=["BATCH_FETCH_ERROR"]
            )

    # ---------- Password Reset Methods ----------

    async def request_password_reset(self, email: str) -> Dict[str, Any]:
        """
        Request password reset for a user.

        This method:
        1. Checks if user exists (but doesn't reveal if not)
        2. Generates secure reset token
        3. Stores token with expiration
        4. Would send email (currently logged only)

        Returns success regardless of user existence for security.
        """
        logger.info(f"Password reset requested for: {email}")

        try:
            user_repo = UserRepository(self.session)

            # Check if user exists
            user = await user_repo.get_by_email(email.lower())

            if user:
                # Generate secure reset token
                reset_token = self._generate_reset_token()
                reset_expires = datetime.now(timezone.utc) + timedelta(hours=1)  # 1 hour expiry

                # Store reset token in user metadata
                metadata = user.metadata or {}
                metadata.update({
                    'password_reset_token': reset_token,
                    'password_reset_expires': reset_expires.isoformat(),
                    'password_reset_requested_at': datetime.now(timezone.utc).isoformat()
                })

                # Update user with reset token
                await user_repo.update_by_id(user.id, metadata=metadata)

                logger.info(
                    f"Password reset token generated for user: {user.id}",
                    extra={
                        'user_id': str(user.id),
                        'email': email,
                        'token_expires': reset_expires.isoformat()
                    }
                )

                # Emit audit event for password reset request
                if user.account_id:
                    try:
                        event_service = EventStoreService(self.session)
                        await event_service.store_event(
                            event_type="auth.password_reset_requested",
                            entity_type="user",
                            entity_id=user.id,
                            account_id=user.account_id,
                            payload={
                                "user_id": str(user.id),
                                "email": email,
                                "token_expires": reset_expires.isoformat()
                            },
                            actor_id=user.id,
                            metadata=None
                        )
                    except Exception as e:
                        logger.warning(f"Failed to emit audit event for password reset request: {e}")

                # TODO: Send actual email
                await self._send_password_reset_email(user, reset_token)

            else:
                logger.info(f"Password reset requested for non-existent email: {email}")
                # Still log as if successful to prevent email enumeration

            # Always return success to prevent email enumeration attacks
            return {
                "success": True,
                "message": "If the email exists, a password reset link has been sent",
                "email": email
            }

        except Exception as e:
            logger.error(f"Error processing password reset request: {e}", exc_info=True)
            # FastAPI handles rollback automatically on exceptions
            # Still return success for security
            return {
                "success": True,
                "message": "If the email exists, a password reset link has been sent",
                "email": email
            }

    async def confirm_password_reset(self, token: str, new_password: str) -> Dict[str, Any]:
        """
        Confirm password reset with token and set new password.

        This method:
        1. Validates the reset token
        2. Checks token expiration
        3. Updates user password
        4. Clears reset token
        5. Logs security event
        """
        logger.info("Processing password reset confirmation")

        try:
            user_repo = UserRepository(self.session)

            # Find user with this reset token
            users = await user_repo.find_by_metadata_key('password_reset_token', token)

            if not users:
                logger.warning("Invalid password reset token attempted")
                raise ValidationException("Invalid or expired reset token")

            user = users[0]  # Should only be one user with this token
            metadata = user.metadata or {}

            # Check token expiration
            expires_str = metadata.get('password_reset_expires')
            if not expires_str:
                logger.warning(f"Password reset token missing expiration for user: {user.id}")
                raise ValidationException("Invalid or expired reset token")

            try:
                expires_at = datetime.fromisoformat(expires_str)
                if expires_at < datetime.now(timezone.utc):
                    logger.warning(f"Expired password reset token used for user: {user.id}")
                    raise ValidationException("Reset token has expired. Please request a new one.")
            except (ValueError, TypeError) as e:
                logger.warning(f"Invalid expiration format in reset token: {e}")
                raise ValidationException("Invalid or expired reset token")

            # Validate new password
            password_errors = self._validate_password(new_password)
            if password_errors:
                raise ValidationException(f"Password validation failed: {'; '.join(password_errors)}")

            # Hash new password
            password_hash = hash_password(new_password)

            # Clear reset token from metadata
            metadata.pop('password_reset_token', None)
            metadata.pop('password_reset_expires', None)
            metadata.pop('password_reset_requested_at', None)

            # Add reset completion info
            metadata.update({
                'password_reset_completed_at': datetime.now(timezone.utc).isoformat(),
                'password_last_changed': datetime.now(timezone.utc).isoformat()
            })

            # Update user password and clear token
            await user_repo.update_by_id(
                user.id,
                password_hash=password_hash,
                metadata=metadata,
                updated_by=user.id  # User updating their own password
            )

            logger.info(
                f"Password reset completed for user: {user.id}",
                extra={
                    'user_id': str(user.id),
                    'email': user.email
                }
            )

            # Emit audit event for password reset completion
            if user.account_id:
                try:
                    event_service = EventStoreService(self.session)
                    await event_service.store_event(
                        event_type="auth.password_reset_completed",
                        entity_type="user",
                        entity_id=user.id,
                        account_id=user.account_id,
                        payload={
                            "user_id": str(user.id),
                            "email": user.email,
                            "reset_method": "token"
                        },
                        actor_id=user.id,
                        metadata=None
                    )
                except Exception as e:
                    logger.warning(f"Failed to emit audit event for password reset completion: {e}")

            return {
                "success": True,
                "message": "Password has been reset successfully",
                "user_id": str(user.id)
            }

        except ValidationException:
            # Re-raise validation errors as-is
            raise
        except Exception as e:
            logger.error(f"Error confirming password reset: {e}", exc_info=True)
            # FastAPI handles rollback automatically on exceptions
            raise DatabaseException("Failed to reset password. Please try again.")

    # ---------- Helper Methods ----------

    def _generate_reset_token(self) -> str:
        """Generate a secure password reset token."""
        import secrets
        # Generate URL-safe token (64 characters)
        return secrets.token_urlsafe(48)

    async def _send_password_reset_email(self, user, reset_token: str) -> None:
        """Send password reset email to user."""
        # TODO: Implement actual email sending
        # For now, log the token for development/testing
        reset_url = f"http://localhost:3000/reset-password?token={reset_token}"

        logger.info(
            f"Password reset email would be sent to: {user.email}",
            extra={
                'user_id': str(user.id),
                'reset_url': reset_url,
                'token': reset_token[:8] + "..." # Log partial token for debugging
            }
        )

        # In production, this would integrate with email service:
        # await email_service.send_password_reset_email(
        #     to_email=user.email,
        #     user_name=user.first_name or user.email,
        #     reset_url=reset_url
        # )

    async def direct_password_reset(self, email: str, new_password: str) -> Dict[str, Any]:
        """
        Direct password reset - for development/testing when no email service is available.

        Args:
            email: User email address
            new_password: New password to set

        Returns:
            Dict with success status and message
        """
        try:
            # Validate password
            if len(new_password) < 8:  # Using 8 as minimum length
                return {
                    "success": False,
                    "message": f"Password must be at least 8 characters long"
                }

            # Create user repository
            user_repo = UserRepository(self.session)

            # Get user by email
            user = await user_repo.get_by_email(email.lower())
            if not user:
                return {
                    "success": False,
                    "message": "User not found"
                }

            logger.info(f"Direct password reset for user: {user.id}")

            # Hash the new password
            password_hash = hash_password(new_password)

            # Update user password and clear any existing reset tokens
            updated_user = await user_repo.update_by_id(
                user.id,
                password_hash=password_hash,
                reset_token=None,
                reset_token_expires=None,
                updated_at=datetime.utcnow()
            )

            logger.info(f"Password reset successful for user: {updated_user.id}")

            # Emit audit event for direct password reset
            if user.account_id:
                try:
                    event_service = EventStoreService(self.session)
                    await event_service.store_event(
                        event_type="auth.password_reset_completed",
                        entity_type="user",
                        entity_id=user.id,
                        account_id=user.account_id,
                        payload={
                            "user_id": str(user.id),
                            "email": user.email,
                            "reset_method": "direct"
                        },
                        actor_id=user.id,
                        metadata=None
                    )
                except Exception as e:
                    logger.warning(f"Failed to emit audit event for direct password reset: {e}")

            return {
                "success": True,
                "message": "Password has been reset successfully",
                "user_id": str(updated_user.id)
            }

        except Exception as e:
            logger.error(f"Error in direct password reset: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": "Password reset failed. Please try again."
            }

    async def get_user_platform_role_identifiers(
        self,
        user_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get all platform role identifiers (IDs, slugs, names) for a user.

        Used for permission checking in workflow approvals.

        Args:
            user_id: User ID
            account_id: Account ID for tenant isolation

        Returns:
            ServiceResult with set of role identifiers
        """
        try:
            from core_platform.services.core.user_role_service import UserRoleService

            # Get user's platform roles via UserRoleService
            user_role_service = UserRoleService(self.session)
            roles_result = await user_role_service.get_user_roles(
                user_id=user_id,
                account_id=account_id,
                include_inherited=True
            )

            identifiers = set()
            role_details = []

            if roles_result.success and roles_result.data:
                roles_list = roles_result.data.get('roles', [])

                for role_data in roles_list:
                    # Add all identifiers (for flexible matching)
                    identifiers.add(role_data['role_id'])
                    identifiers.add(role_data['role_slug'])
                    identifiers.add(role_data['role_name'])

                    role_details.append({
                        'id': role_data['role_id'],
                        'slug': role_data['role_slug'],
                        'name': role_data['role_name'],
                        'description': role_data.get('description')
                    })

            return ServiceResult.success_result(
                message=f"Retrieved {len(role_details)} platform roles for user",
                data={
                    'identifiers': identifiers,  # Set of IDs/slugs/names for permission checks
                    'roles': role_details  # Detailed role info for display
                },
                metadata={
                    'user_id': str(user_id),
                    'account_id': str(account_id),
                    'role_count': len(role_details)
                }
            )

        except Exception as e:
            logger.error(f"Failed to get platform roles for user {user_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve user platform roles",
                errors=[str(e)],
                metadata={'user_id': str(user_id)}
            )

    async def get_user_business_role_identifiers(
        self,
        user_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get all business role identifiers (IDs, codes, names) for a user.

        Used for permission checking in workflow approvals.

        Args:
            user_id: User ID
            account_id: Account ID for tenant isolation

        Returns:
            ServiceResult with set of role identifiers
        """
        try:
            from core_platform.repositories.playbook.role_map import RoleMapRepository
            
            # Get user's business role mappings
            role_map_repo = RoleMapRepository(self.session)
            role_maps = await role_map_repo.find_by_user(
                user_id=user_id,
                account_id=account_id
            )
            
            identifiers = set()
            role_details = []
            
            for role_map in role_maps:
                # Eager load the business_role if needed
                if not role_map.business_role:
                    continue
                
                br = role_map.business_role
                
                # Add all identifiers (for flexible matching)
                identifiers.add(str(br.id))
                identifiers.add(br.code)
                identifiers.add(br.name)
                
                role_details.append({
                    'id': str(br.id),
                    'code': br.code,
                    'name': br.name,
                    'description': br.description
                })

            return ServiceResult.success_result(
                message=f"Retrieved {len(role_details)} business roles for user",
                data={
                    'identifiers': identifiers,  # Set of IDs/codes/names for permission checks
                    'roles': role_details  # Detailed role info for display
                },
                metadata={
                    'user_id': str(user_id),
                    'account_id': str(account_id),
                    'role_count': len(role_details)
                }
            )

        except Exception as e:
            logger.error(f"Failed to get business roles for user {user_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve user business roles",
                errors=[str(e)],
                metadata={'user_id': str(user_id)}
            )

    async def list_users_with_result(
        self,
        *,
        account_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        status: Optional[str] = None,
        search_term: Optional[str] = None,
        role_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List users with optional filtering.

        Args:
            account_id: Filter by account
            workspace_id: Filter by workspace
            department_id: Filter by department
            status: Filter by status (active, inactive, pending)
            search_term: Search by name or email
            role_id: Filter by assigned role
            limit: Maximum results
            offset: Pagination offset

        Returns:
            ServiceResult with list of users
        """
        try:
            user_repo = UserRepository(self.session)
            
            # Build filters based on scope
            if workspace_id:
                users = await user_repo.get_users_by_workspace(
                    workspace_id=workspace_id,
                    status=UserStatus(status) if status else None,
                    role_id=role_id,
                    limit=limit,
                    offset=offset
                )
            elif account_id:
                users = await user_repo.get_users_by_account(
                    account_id=account_id,
                    status=UserStatus(status) if status else None,
                    role_id=role_id,
                    limit=limit,
                    offset=offset
                )
            else:
                # No scope provided - return error for security
                return ServiceResult.error_result(
                    message="Either account_id or workspace_id is required",
                    errors=["Missing scope filter"],
                    metadata={}
                )
            
            # Filter by department if specified
            if department_id:
                users = [
                    u for u in users
                    if any(dm.department_id == department_id for dm in u.department_memberships)
                ]
            
            # Filter by search term if specified
            if search_term:
                search_lower = search_term.lower()
                users = [
                    u for u in users
                    if search_lower in u.email.lower() or
                       (u.first_name and search_lower in u.first_name.lower()) or
                       (u.last_name and search_lower in u.last_name.lower())
                ]
            
            # Serialize users
            user_data = []
            for user in users:
                user_data.append({
                    "id": str(user.id),
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "full_name": f"{user.first_name} {user.last_name}" if user.first_name and user.last_name else user.email,
                    "status": user.status.value if isinstance(user.status, UserStatus) else str(user.status),
                    "created_at": user.created_at.isoformat() if user.created_at else None,
                    "role_count": len(user.user_roles) if user.user_roles else 0,
                    "department_count": len(user.department_memberships) if user.department_memberships else 0,
                })
            
            return ServiceResult.success_result(
                message=f"Found {len(user_data)} users",
                data={
                    "users": user_data,
                    "total_count": len(user_data),
                    "offset": offset,
                    "limit": limit,
                },
                metadata={
                    "account_id": str(account_id) if account_id else None,
                    "workspace_id": str(workspace_id) if workspace_id else None,
                    "department_id": str(department_id) if department_id else None,
                    "filters_applied": {
                        "status": status,
                        "search_term": search_term,
                        "role_id": str(role_id) if role_id else None,
                    }
                }
            )

        except Exception as exc:
            logger.error(f"Failed to list users: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list users",
                errors=[str(exc)],
                metadata={}
            )

    async def get_user_detail_with_result(
        self,
        *,
        user_id: Optional[UUID] = None,
        email: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get detailed information about a user.

        Args:
            user_id: User ID to look up
            email: Email address to look up

        Returns:
            ServiceResult with user details including roles, departments, workspaces, permissions
        """
        try:
            if not user_id and not email:
                return ServiceResult.error_result(
                    message="Either user_id or email is required",
                    errors=["Missing identifier"],
                    metadata={}
                )

            user_repo = UserRepository(self.session)
            
            # Fetch user
            if user_id:
                user = await user_repo.get_by_id(user_id)
            else:
                user = await user_repo.get_by_email(email)
            
            if not user:
                return ServiceResult.error_result(
                    message="User not found",
                    errors=["User does not exist"],
                    metadata={"user_id": str(user_id) if user_id else None, "email": email}
                )
            
            # Collect all permissions from roles
            permissions_set = set()
            roles_data = []
            
            for user_role in user.user_roles:
                if not user_role.role:
                    continue
                
                roles_data.append({
                    "id": str(user_role.role.id),
                    "name": user_role.role.name,
                    "slug": user_role.role.slug,
                    "scope": user_role.role.scope,
                })
                
                # Collect permissions from this role
                if user_role.role.role_permissions:
                    for role_perm in user_role.role.role_permissions:
                        if role_perm.permission:
                            permissions_set.add(role_perm.permission.key)
            
            # Collect departments
            departments_data = []
            for dept_membership in user.department_memberships:
                if dept_membership.status == 'active' and dept_membership.department:
                    departments_data.append({
                        "id": str(dept_membership.department.id),
                        "name": dept_membership.department.name,
                        "slug": dept_membership.department.slug,
                        "role": dept_membership.role,
                    })
            
            # Collect workspaces
            workspaces_data = []
            for ws_membership in user.workspace_memberships:
                if ws_membership.status == 'active' and ws_membership.workspace:
                    workspaces_data.append({
                        "id": str(ws_membership.workspace.id),
                        "name": ws_membership.workspace.name,
                        "slug": ws_membership.workspace.slug,
                    })
            
            # Build user detail response
            user_detail = {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "full_name": f"{user.first_name} {user.last_name}" if user.first_name and user.last_name else user.email,
                "status": user.status.value if isinstance(user.status, UserStatus) else str(user.status),
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "updated_at": user.updated_at.isoformat() if user.updated_at else None,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            }
            
            return ServiceResult.success_result(
                message="User details retrieved successfully",
                data={
                    "user": user_detail,
                    "roles": roles_data,
                    "departments": departments_data,
                    "workspaces": workspaces_data,
                    "permissions": sorted(list(permissions_set)),
                },
                metadata={
                    "user_id": str(user.id),
                    "role_count": len(roles_data),
                    "department_count": len(departments_data),
                    "workspace_count": len(workspaces_data),
                    "permission_count": len(permissions_set),
                }
            )

        except Exception as exc:
            logger.error(f"Failed to get user detail: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get user details",
                errors=[str(exc)],
                metadata={}
            )

    async def _send_welcome_email(
        self,
        user: User,
        temp_password: Optional[str] = None
    ) -> None:
        """Send welcome email to new user."""
        # TODO: Implement email sending
        logger.info(f"Would send welcome email to {user.email}")
        if temp_password:
            logger.debug(f"Temporary password included in email")
        pass
