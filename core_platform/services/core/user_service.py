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

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.repositories import UserRepository
from core_platform.repositories import AccountMembershipRepository
from core_platform.repositories import WorkspaceMembershipRepository
from core_platform.repositories import UserRoleRepository
from core_platform.repositories import DepartmentMembershipRepository

from core_platform.entities.core.user import User
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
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
from core_platform.utils.database import DatabaseContext, with_retry
# Validation methods are now part of BaseService and local methods
from core_platform.auth.password import hash_password, verify_password
from core_platform.services.audit import audit_event
from core_platform.services.audit_service import AuditService, AuditSeverity
from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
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

        # Track rate limiting (already in BaseService)
        self._rate_limit_cache: Dict[str, List[datetime]] = {}

    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "UserService"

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

            # Use session if provided in data, otherwise use service session
            session = data.get('session') or self.session
            if not session:
                async with DatabaseContext(async_session, "create_user_clean") as ctx:
                    session = ctx.session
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
                    await ctx.commit()
            else:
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

    async def _async_audit_log(self, audit_service: AuditService, method_name: str, *args, **kwargs):
        """
        Fire-and-forget async audit logging.
        Runs in background without blocking main operation.
        Logs any errors but doesn't raise them.
        """
        try:
            # Get the method from audit service
            method = getattr(audit_service, method_name)
            # Call it with provided arguments
            await method(*args, **kwargs)
            logger.debug(f"Async audit log successful: {method_name}")
        except Exception as e:
            # Log the error but don't propagate it
            logger.error(
                f"Async audit logging failed for {method_name}: {e}",
                extra={'method': method_name, 'error': str(e)},
                exc_info=True
            )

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
                # Email validation
                if not email:
                    raise ValidationException("Email is required")

                email = email.lower().strip()
                email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
                if not re.match(email_pattern, email):
                    raise ValidationException(f"Invalid email format: {email}")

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
            audit_service = AuditService(session)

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

                # Create audit log for user creation (async, non-blocking)
                asyncio.create_task(
                    self._async_audit_log(
                        audit_service,
                        'log_user_audit',
                        user_id=user.id,
                        action="USER_CREATED",
                        performed_by=current_user_id,
                        details={
                            'email': email,
                            'first_name': first_name,
                            'last_name': last_name,
                            'account_id': str(account_id) if account_id else None,
                            'status': "active",
                            'temp_password_generated': temp_password is not None,
                            'welcome_email_sent': send_welcome_email
                        }
                    )
                )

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

                        # Audit membership creation (async, non-blocking)
                        asyncio.create_task(
                            self._async_audit_log(
                                audit_service,
                                'log_account_audit',
                                account_id=account_id,
                                action="ACCOUNT_MEMBERSHIP_CREATED",
                                performed_by=current_user_id,
                                details={'user_id': str(user.id), 'account_id': str(account_id)}
                            )
                        )

                    except Exception as e:
                        logger.error(
                            f"Failed to add user to account: {e}",
                            extra={'user_id': str(user.id), 'account_id': str(account_id)},
                            exc_info=True
                        )
                        raise DatabaseException(f"Failed to add user to account: {str(e)}")

                # Assign roles if specified (multiple roles support)
                if role_ids:
                    for role_id in role_ids:
                        try:
                            # Create UserRole entry for each role
                            await user_role_repo.create(
                                user_id=user.id,
                                role_id=role_id,
                                account_id=account_id,
                                scope="account",  # Default to account scope
                                assigned_by=current_user_id,
                                created_by=current_user_id,
                                updated_by=current_user_id
                            )
                            logger.debug(f"Assigned role {role_id} to user {user.id}")
                        except Exception as e:
                            logger.warning(f"Failed to assign role {role_id}: {e}")

                # Handle backward compatibility - if role_slug provided but not role_ids
                elif role_slug:
                    from core_platform.services.core.role_service import RoleService
                    role_service = RoleService(session)
                    try:
                        result = await role_service.assign_role_to_user(
                            user_id=user.id,
                            role_slug=role_slug,
                            account_id=account_id,
                            workspace_id=None,  # Account-level role
                            assigned_by=current_user_id
                        )
                        if result.success:
                            logger.debug(f"Assigned role {role_slug} to user")
                        else:
                            logger.warning(f"Failed to assign role: {result.message}")
                    except Exception as e:
                        logger.warning(f"Failed to assign role: {e}")

                # Assign departments if specified (many-to-many relationship)
                if department_ids:
                    for department_id in department_ids:
                        try:
                            # Create DepartmentMembership entry for each department
                            await department_membership_repo.add_user_to_department(
                                department_id=department_id,
                                user_id=user.id,
                                role='member',  # Default role
                                created_by=current_user_id
                            )
                            logger.debug(f"Added user {user.id} to department {department_id}")
                        except Exception as e:
                            logger.warning(f"Failed to add user to department {department_id}: {e}")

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

            # Initialize session
            if self.session:
                session = self.session
                own_session = False
            else:
                session = async_session()
                own_session = True

            try:
                async with DatabaseContext(session, "authenticate_user") as ctx:
                    user_repo = UserRepository(ctx.session)
                    audit_service = AuditService(
                        ctx.session,
                        request_id=request_id or self.request_id,
                        session_id=self.session_id
                    )

                    # Get user by email
                    user = await user_repo.get_by_email(email)
                    if not user:
                        logger.warning(
                            f"Authentication failed: user not found",
                            extra={'email': email, 'reason': 'user_not_found'}
                        )

                        # Log failed attempt (without revealing user doesn't exist)
                        # Create a dummy user object for audit
                        from core_platform.entities.core.user import User as UserEntity
                        dummy_user = UserEntity(id=UUID('00000000-0000-0000-0000-000000000000'))
                        await audit_service.log_change(
                            entity=dummy_user,
                            action="LOGIN_FAILED",
                            new_values={'email': email, 'reason': 'invalid_credentials'},
                            severity=AuditSeverity.WARNING
                        )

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

                            await audit_service.log_change(
                                entity=user,
                                action="LOGIN_BLOCKED_LOCKED",
                                new_values={'reason': 'account_locked'},
                                severity=AuditSeverity.SECURITY
                            )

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

                        # Audit failed login
                        await audit_service.log_change(
                            entity=user,
                            action="LOGIN_FAILED",
                            new_values={
                                'reason': 'invalid_password',
                                'failed_attempts': failed_attempts,
                                'locked': failed_attempts >= self.MAX_LOGIN_ATTEMPTS
                            },
                            severity=AuditSeverity.WARNING if failed_attempts < 3 else AuditSeverity.SECURITY
                        )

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

                        await audit_service.log_change(
                            entity=user,
                            action="LOGIN_BLOCKED_INACTIVE",
                            new_values={'status': user.status},
                            severity=AuditSeverity.WARNING
                        )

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
                        account_membership_repo = AccountMembershipRepository(ctx.session)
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

                    # Audit successful login
                    await audit_service.log_change(
                        entity=user,
                        action="LOGIN_SUCCESS",
                        new_values={
                            'account_id': str(account_id) if account_id else None,
                            'login_time': datetime.now(timezone.utc).isoformat()
                        },
                        metadata={
                            'ip_address': self.log_context.get('ip_address'),
                            'user_agent': self.log_context.get('user_agent')
                        },
                        severity=AuditSeverity.INFO
                    )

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

            finally:
                if own_session:
                    await session.close()

    # ---------- User Updates ----------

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
        # Membership updates (if provided, they will be synced)
        role_ids: Optional[List[UUID]] = None,
        department_ids: Optional[List[UUID]] = None,
        workspace_ids: Optional[List[UUID]] = None,
        default_workspace_id: Optional[UUID] = None,
        # Context for scoped role operations and auditing
        account_id: Optional[UUID] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> User:
        """
        Update user profile information.

        Args:
            user_id: User to update
            first_name: New first name
            last_name: New last name
            display_name: New display name
            avatar_url: New avatar URL
            current_user_id: User performing update
            request_id: Request ID for tracing

        Returns:
            Updated user
        """
        with LogContext(request_id=request_id):
            logger.info(
                "Updating user",
                extra={'user_id': str(user_id)}
            )

            async with DatabaseContext(async_session, "update_user") as ctx:
                user_repo = UserRepository(ctx.session)
                user_role_repo = UserRoleRepository(ctx.session, current_user_id=current_user_id, request_id=request_id)
                dept_repo = DepartmentMembershipRepository(ctx.session)
                ws_repo = WorkspaceMembershipRepository(ctx.session)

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

                if update_data:
                    update_data['updated_by'] = current_user_id

                    # Update user in transaction
                    async with ctx.transaction("update_user_profile"):
                        user = await user_repo.update_by_id(user_id, **update_data)

                        logger.info(
                            f"Updated user: {user_id}",
                            extra={
                                'user_id': str(user_id),
                                'fields_updated': list(update_data.keys())
                            }
                        )
                # Group membership sync + default preference in a single transaction
                async with ctx.transaction("sync_memberships_and_preferences"):
                    # --- Sync role assignments if provided ---
                    if role_ids is not None:
                        # Current roles (account-scoped)
                        current_roles = await user_role_repo.get_user_roles(
                            user_id=user_id,
                            account_id=account_id,
                            workspace_id=None,
                            include_inherited=False
                        )
                        current_role_ids = {r.id for r in current_roles}
                        desired_role_ids = set(role_ids)

                    # Remove roles not desired
                    for rid in current_role_ids - desired_role_ids:
                        try:
                            async with ctx.transaction("remove_role"):
                                await user_role_repo.remove_role(
                                    user_id=user_id,
                                    role_id=rid,
                                    account_id=account_id,
                                    workspace_id=None,
                                    hard_delete=False
                                )
                        except Exception:
                            logger.warning("Failed removing role during sync", exc_info=True)

                        # Add missing roles
                    for rid in desired_role_ids - current_role_ids:
                        try:
                            async with ctx.transaction("assign_role"):
                                await user_role_repo.assign_role(
                                    user_id=user_id,
                                    role_id=rid,
                                    account_id=account_id,
                                    workspace_id=None
                                )
                        except Exception:
                            logger.warning("Failed assigning role during sync", exc_info=True)

                    # --- Sync department memberships if provided ---
                    if department_ids is not None:
                        current_depts = await dept_repo.list_departments_for_user(user_id)
                        current_dept_ids = {m.department_id for m in current_depts}
                        desired_dept_ids = set(department_ids)

                        # Remove memberships not desired
                        for did in current_dept_ids - desired_dept_ids:
                            try:
                                async with ctx.transaction("remove_department_membership"):
                                    await dept_repo.remove(department_id=did, user_id=user_id, hard=True)
                            except Exception:
                                logger.warning("Failed removing department during sync", exc_info=True)

                        # Add missing memberships
                        for did in desired_dept_ids - current_dept_ids:
                            try:
                                async with ctx.transaction("add_department_membership"):
                                    await dept_repo.add(
                                        department_id=did,
                                        user_id=user_id,
                                        role='member',
                                        status='active',
                                        created_by=current_user_id
                                    )
                            except Exception:
                                logger.warning("Failed adding department during sync", exc_info=True)

                    # --- Sync workspace memberships if provided ---
                    if workspace_ids is not None:
                        current_ws = await ws_repo.list_workspaces_for_user(user_id)
                        current_ws_ids = {m.workspace_id for m in current_ws}
                        desired_ws_ids = set(workspace_ids)

                        # If a default is set but not in desired, include it
                        if default_workspace_id is not None and default_workspace_id not in desired_ws_ids:
                            desired_ws_ids.add(default_workspace_id)

                        # Remove memberships not desired
                        for wid in current_ws_ids - desired_ws_ids:
                            try:
                                async with ctx.transaction("remove_workspace_membership"):
                                    await ws_repo.remove(workspace_id=wid, user_id=user_id, hard=True)
                            except Exception:
                                logger.warning("Failed removing workspace during sync", exc_info=True)

                        # Add missing memberships
                        for wid in desired_ws_ids - current_ws_ids:
                            try:
                                async with ctx.transaction("add_workspace_membership"):
                                    await ws_repo.add(
                                        workspace_id=wid,
                                        user_id=user_id,
                                        status='active',
                                        created_by=current_user_id
                                    )
                            except Exception:
                                logger.warning("Failed adding workspace during sync", exc_info=True)

                    # --- Persist default workspace preference if provided ---
                    if default_workspace_id is not None:
                        # Validate membership if workspace_ids not provided
                        if workspace_ids is None:
                            current_ws = await ws_repo.list_workspaces_for_user(user_id)
                            current_ws_ids = {m.workspace_id for m in current_ws}
                            if default_workspace_id not in current_ws_ids:
                                raise ValidationException("default_workspace_id must be one of the user's workspaces")

                        # Store in user.settings as preference
                        settings = dict(user.settings or {})
                        settings['default_workspace_id'] = str(default_workspace_id) if default_workspace_id else None
                        async with ctx.transaction("persist_default_workspace"):
                            await user_repo.update_by_id(user_id, settings=settings)

                # Persist all updates and membership syncs
                await ctx.commit()

                return user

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

            async with DatabaseContext(async_session, "change_password") as ctx:
                user_repo = UserRepository(ctx.session)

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

                # Update password in transaction
                async with ctx.transaction("change_password"):
                    await user_repo.update_by_id(
                        user_id,
                        password_hash=new_password_hash,
                        updated_by=user_id
                    )

                    # Emit audit event
                    try:
                        event_service = EventStoreService(ctx.session)
                        await event_service.store_event(
                            event_type="user.password_changed",
                            entity_type="user",
                            entity_id=user_id,
                            account_id=user.account_id,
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

            async with DatabaseContext(async_session, "get_user_by_email") as ctx:
                user_repo = UserRepository(ctx.session)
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

            async with DatabaseContext(async_session, "get_user_by_id") as ctx:
                user_repo = UserRepository(ctx.session)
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

            async with DatabaseContext(async_session, "search_users") as ctx:
                user_repo = UserRepository(ctx.session)

                return await user_repo.search_users(
                    search=search,
                    status=status,
                    page=page,
                    page_size=page_size
                )

    # ---------- User Status Management ----------

    # # Removed log_timing decorator
    @with_retry(max_attempts=3)
    async def suspend_user(
        self,
        *,
        user_id: UUID,
        reason: str,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> User:
        """
        Suspend a user account.

        Args:
            user_id: User to suspend
            reason: Reason for suspension
            current_user_id: User performing suspension
            request_id: Request ID for tracing

        Returns:
            Updated user
        """
        with LogContext(request_id=request_id):
            logger.info(
                "Suspending user",
                extra={
                    'user_id': str(user_id),
                    'reason': reason
                }
            )

            async with DatabaseContext(async_session, "suspend_user") as ctx:
                user_repo = UserRepository(ctx.session)

                # Update status in transaction
                async with ctx.transaction("suspend_user"):
                    user = await user_repo.update_by_id(
                        user_id,
                        status=UserStatus.SUSPENDED.value,
                        updated_by=current_user_id
                    )

                    if not user:
                        raise ResourceNotFoundException(f"User {user_id} not found")

                    # Emit audit event
                    try:
                        event_service = EventStoreService(ctx.session)
                        await event_service.store_event(
                            event_type="user.suspended",
                            entity_type="user",
                            entity_id=user_id,
                            account_id=user.account_id,
                            payload={
                                "user_id": str(user_id),
                                "email": user.email,
                                "full_name": user.full_name,
                                "reason": reason,
                                "previous_status": UserStatus.ACTIVE.value,
                                "new_status": UserStatus.SUSPENDED.value
                            },
                            actor_id=current_user_id,
                            metadata={"request_id": request_id} if request_id else None
                        )
                    except Exception as e:
                        logger.warning(f"Failed to emit audit event for user suspension: {e}")

                    logger.info(
                        f"User suspended: {user_id}",
                        extra={
                            'user_id': str(user_id),
                            'reason': reason
                        }
                    )

                    return user

    # # Removed log_timing decorator
    @with_retry(max_attempts=3)
    async def reactivate_user(
        self,
        *,
        user_id: UUID,
        reason: str,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
    ) -> User:
        """
        Reactivate a suspended user account.

        Args:
            user_id: User to reactivate
            reason: Reason for reactivation
            current_user_id: User performing reactivation
            request_id: Request ID for tracing

        Returns:
            Updated user
        """
        with LogContext(request_id=request_id):
            logger.info(
                "Reactivating user",
                extra={
                    'user_id': str(user_id),
                    'reason': reason
                }
            )

            async with DatabaseContext(async_session, "reactivate_user") as ctx:
                user_repo = UserRepository(ctx.session)

                # Update status in transaction
                async with ctx.transaction("reactivate_user"):
                    user = await user_repo.update_by_id(
                        user_id,
                        status=UserStatus.ACTIVE.value,
                        updated_by=current_user_id
                    )

                    if not user:
                        raise ResourceNotFoundException(f"User {user_id} not found")

                    # Emit audit event
                    try:
                        event_service = EventStoreService(ctx.session)
                        await event_service.store_event(
                            event_type="user.reactivated",
                            entity_type="user",
                            entity_id=user_id,
                            account_id=user.account_id,
                            payload={
                                "user_id": str(user_id),
                                "email": user.email,
                                "full_name": user.full_name,
                                "reason": reason,
                                "previous_status": UserStatus.SUSPENDED.value,
                                "new_status": UserStatus.ACTIVE.value
                            },
                            actor_id=current_user_id,
                            metadata={"request_id": request_id} if request_id else None
                        )
                    except Exception as e:
                        logger.warning(f"Failed to emit audit event for user reactivation: {e}")

                    logger.info(
                        f"User reactivated: {user_id}",
                        extra={
                            'user_id': str(user_id),
                            'reason': reason
                        }
                    )

                    return user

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
                async with DatabaseContext(async_session, "list_users") as ctx:
                    user_repo = UserRepository(ctx.session)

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

                    # Get role service to fetch user roles
                    from .user_role_service import UserRoleService
                    from .department_service import DepartmentService
                    user_role_service = UserRoleService(ctx.session)
                    department_service = DepartmentService(ctx.session)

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
                                        "description": role_data.get("role_description", ""),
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

                        user_data = {
                            "id": str(user.id),
                            "email": user.email,
                            "first_name": user.first_name,
                            "last_name": user.last_name,
                            "display_name": user.display_name,
                            "status": user.status,
                            "email_verified": user.email_verified,
                            "avatar_url": user.avatar_url,
                            "is_active": user.status == "active",
                            "is_verified": user.email_verified,
                            "account_id": str(account_id),
                            "workspace_id": str(display_workspace_id) if display_workspace_id else None,
                            "roles": roles,
                            "departments": departments,
                            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                            "created_at": user.created_at.isoformat() if user.created_at else None,
                            "updated_at": user.updated_at.isoformat() if user.updated_at else None
                        }
                        user_list.append(user_data)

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
    async def soft_delete_user(
        self,
        user_id: UUID,
        *,
        deleted_by: UUID,
        request_id: Optional[str] = None,
    ) -> bool:
        """
        Soft delete a user.

        Args:
            user_id: User to delete
            deleted_by: User performing deletion
            request_id: Request ID for tracing

        Returns:
            True if deleted
        """
        with LogContext(request_id=request_id):
            logger.info(f"Soft deleting user: {user_id}")

            async with DatabaseContext(async_session, "soft_delete_user") as ctx:
                user_repo = UserRepository(ctx.session)

                async with ctx.transaction("soft_delete"):
                    user = await user_repo.get_by_id(user_id)
                    if not user:
                        raise ResourceNotFoundException(f"User {user_id} not found")

                    # Update user fields for soft delete
                    user.deleted_at = datetime.now(timezone.utc)
                    user.deleted_by = deleted_by
                    user.is_active = False

                    # Emit audit event
                    try:
                        event_service = EventStoreService(ctx.session)
                        await event_service.store_event(
                            event_type="user.deleted",
                            entity_type="user",
                            entity_id=user_id,
                            account_id=user.account_id,
                            payload={
                                "user_id": str(user_id),
                                "email": user.email,
                                "full_name": user.full_name,
                                "deletion_type": "soft_delete"
                            },
                            actor_id=deleted_by,
                            metadata={"request_id": request_id} if request_id else None
                        )
                    except Exception as e:
                        logger.warning(f"Failed to emit audit event for user deletion: {e}")

                    await ctx.commit()

                    logger.info(f"User soft deleted: {user_id}")
                    return True

    # # Removed log_timing decorator
    # Deprecated: create_user_simple removed - use create_user directly with session management

    async def update_user_simple(
        self,
        user_id: UUID,
        *,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        is_active: Optional[bool] = None,
        updated_by: UUID,
        request_id: Optional[str] = None,
    ) -> User:
        """
        Simple user update that manages its own session.

        Args:
            user_id: User ID to update
            first_name: New first name
            last_name: New last name
            is_active: New active status
            updated_by: User performing update
            request_id: Request ID for tracing

        Returns:
            Updated user
        """
        with LogContext(request_id=request_id):
            logger.debug(f"Updating user: {user_id}")

            async with DatabaseContext(async_session, "update_user_simple") as ctx:
                user_repo = UserRepository(ctx.session)

                async with ctx.transaction("update_user"):
                    user = await user_repo.get_by_id(user_id)
                    if not user:
                        raise ResourceNotFoundException(f"User {user_id} not found")

                    # Update fields if provided
                    if first_name is not None:
                        user.first_name = first_name
                    if last_name is not None:
                        user.last_name = last_name
                    if is_active is not None:
                        user.is_active = is_active

                    user.updated_by = updated_by
                    user.updated_at = datetime.now(timezone.utc)

                    await ctx.commit()

                    logger.info(f"User updated: {user_id}")
                    return user

    # # Removed log_timing decorator
    # Note: Simple methods below can be refactored to use main methods with session management

    async def change_password_simple(
        self,
        user_id: UUID,
        *,
        current_password: str,
        new_password: str,
        request_id: Optional[str] = None,
    ) -> bool:
        """
        Simple password change that manages its own session.

        Args:
            user_id: User ID
            current_password: Current password
            new_password: New password
            request_id: Request ID for tracing

        Returns:
            True if successful
        """
        with LogContext(request_id=request_id):
            logger.debug(f"Changing password for user: {user_id}")

            async with DatabaseContext(async_session, "change_password_simple") as ctx:
                user_repo = UserRepository(ctx.session)

                async with ctx.transaction("change_password"):
                    user = await user_repo.get_by_id(user_id)
                    if not user:
                        raise ResourceNotFoundException(f"User {user_id} not found")

                    # Verify current password
                    if not verify_password(current_password, user.password_hash):
                        return False

                    # Hash new password
                    user.password_hash = hash_password(new_password)
                    user.updated_at = datetime.now(timezone.utc)

                    await ctx.commit()

                    logger.info(f"Password changed for user: {user_id}")
                    return True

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
            from sqlalchemy import select
            from core_platform.entities.core.user import User

            logger.info(f"Batch fetching {len(user_ids)} users")

            stmt = select(User).where(User.id.in_(user_ids))
            result = await self.session.execute(stmt)
            users = result.scalars().all()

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
                await self.session.commit()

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
            await self.session.rollback()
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

            await self.session.commit()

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
            await self.session.rollback()
            raise DatabaseException("Failed to reset password. Please try again.")

    # ---------- Helper Methods ----------

    def _generate_temporary_password(self) -> str:
        """Generate a secure temporary password."""
        import secrets
        import string

        alphabet = string.ascii_letters + string.digits + "!@#$%"
        password = ''.join(secrets.choice(alphabet) for _ in range(12))
        return password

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
