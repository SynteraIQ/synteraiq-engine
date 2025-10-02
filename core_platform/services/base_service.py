"""
Base service class for consistent service implementation.

Provides common functionality for all services.
"""

from __future__ import annotations
from typing import Optional, Dict, List, Any
from uuid import UUID
from datetime import datetime, timezone, timedelta
from abc import ABC, abstractmethod
import re

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.utils.logging import get_logger, LogContext
from core_platform.exceptions import ValidationException, RateLimitException

logger = get_logger(__name__)


class BaseService(ABC):
    """
    Base service class providing common functionality.
    
    Features:
    - Consistent initialization pattern
    - Rate limiting support
    - Common validation methods
    - Audit service integration
    - Session management
    - Logging context
    """
    
    # Default rate limiting settings (can be overridden)
    RATE_LIMIT_WINDOW_SECONDS = 60
    RATE_LIMIT_MAX_ATTEMPTS = 100
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """
        Initialize base service with common context.
        
        Args:
            session: Database session (optional)
            current_user_id: Current authenticated user
            request_id: Request ID for tracing
            session_id: Session ID for audit
        """
        self.session = session
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.session_id = session_id
        
        # Set up logging context
        self.log_context = LogContext(
            service=self.__class__.__name__,
            request_id=request_id,
            user_id=str(current_user_id) if current_user_id else None,
            session_id=session_id
        )
        
        # Rate limiting cache
        self._rate_limit_cache: Dict[str, List[datetime]] = {}
        
        # Cache for expensive operations (service-specific)
        self._cache: Dict[str, Any] = {}
        
        # Initialize service-specific logger
        self.logger = get_logger(self.__class__.__module__ + '.' + self.__class__.__name__)
        
        logger.debug(
            f"Initialized {self.__class__.__name__}",
            extra={
                'user_id': str(current_user_id) if current_user_id else None,
                'request_id': request_id,
                'session_id': session_id
            }
        )
    
    # ========== Session Management ==========
    
    async def get_session(self) -> AsyncSession:
        """
        Get database session (use existing or create new).
        
        Returns:
            Database session
        """
        if self.session:
            return self.session
        return async_session()
    
    def get_audit_service(self, session: AsyncSession):
        """
        Get audit service instance.
        
        Args:
            session: Database session
            
        Returns:
            Configured audit service
        """
        # Import here to avoid circular dependency
        from .audit_service import AuditService
        
        return AuditService(
            session,
            request_id=self.request_id,
            session_id=self.session_id
        )
    
    # ========== Rate Limiting ==========
    
    def check_rate_limit(
        self,
        key: str,
        max_attempts: Optional[int] = None,
        window_seconds: Optional[int] = None
    ) -> bool:
        """
        Check if an operation is rate limited.
        
        Args:
            key: Unique key for rate limiting (e.g., "user:123:action")
            max_attempts: Maximum attempts allowed (uses default if not specified)
            window_seconds: Time window in seconds (uses default if not specified)
            
        Returns:
            True if within rate limit, False if exceeded
            
        Raises:
            RateLimitException: If configured to raise on limit
        """
        max_attempts = max_attempts or self.RATE_LIMIT_MAX_ATTEMPTS
        window_seconds = window_seconds or self.RATE_LIMIT_WINDOW_SECONDS
        
        now = datetime.now(timezone.utc)
        window_start = now - timedelta(seconds=window_seconds)
        
        # Initialize cache for key if needed
        if key not in self._rate_limit_cache:
            self._rate_limit_cache[key] = []
        
        # Clean old entries
        self._rate_limit_cache[key] = [
            t for t in self._rate_limit_cache[key]
            if t > window_start
        ]
        
        # Check limit
        if len(self._rate_limit_cache[key]) >= max_attempts:
            logger.warning(
                f"Rate limit exceeded",
                extra={
                    'key': key,
                    'attempts': len(self._rate_limit_cache[key]),
                    'max_attempts': max_attempts,
                    'window_seconds': window_seconds
                }
            )
            return False
        
        # Add current attempt
        self._rate_limit_cache[key].append(now)
        return True
    
    def enforce_rate_limit(
        self,
        key: str,
        max_attempts: Optional[int] = None,
        window_seconds: Optional[int] = None,
        message: Optional[str] = None
    ):
        """
        Enforce rate limiting by raising exception if exceeded.
        
        Args:
            key: Unique key for rate limiting
            max_attempts: Maximum attempts allowed
            window_seconds: Time window in seconds
            message: Custom error message
            
        Raises:
            RateLimitException: If rate limit exceeded
        """
        if not self.check_rate_limit(key, max_attempts, window_seconds):
            raise RateLimitException(
                message or "Too many attempts. Please try again later."
            )
    
    # ========== Common Validation ==========
    
    @staticmethod
    def validate_email(email: str) -> str:
        """
        Validate and normalize email address.
        
        Args:
            email: Email address to validate
            
        Returns:
            Normalized email address
            
        Raises:
            ValidationException: If email is invalid
        """
        if not email:
            raise ValidationException("Email is required")
        
        email = email.lower().strip()
        
        # Basic email regex pattern
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, email):
            raise ValidationException(f"Invalid email format: {email}")
        
        # Check length
        if len(email) > 255:
            raise ValidationException("Email address too long (max 255 characters)")
        
        # Check for common typos
        if email.endswith('@gmail.con') or email.endswith('@gmail.cm'):
            raise ValidationException(
                f"Possible typo in email domain. Did you mean '@gmail.com'?"
            )
        
        return email
    
    @staticmethod
    def validate_uuid(value: Any, field_name: str = "ID") -> UUID:
        """
        Validate UUID value.
        
        Args:
            value: Value to validate as UUID
            field_name: Field name for error messages
            
        Returns:
            Valid UUID object
            
        Raises:
            ValidationException: If value is not a valid UUID
        """
        if not value:
            raise ValidationException(f"{field_name} is required")
        
        if isinstance(value, UUID):
            return value
        
        try:
            return UUID(str(value))
        except (TypeError, ValueError) as e:
            raise ValidationException(f"Invalid {field_name}: {value}")
    
    @staticmethod
    def validate_string(
        value: str,
        field_name: str,
        min_length: int = 1,
        max_length: int = 255,
        pattern: Optional[str] = None,
        allowed_chars: Optional[str] = None
    ) -> str:
        """
        Validate string value with various constraints.
        
        Args:
            value: String to validate
            field_name: Field name for error messages
            min_length: Minimum length
            max_length: Maximum length
            pattern: Regex pattern to match
            allowed_chars: String of allowed characters
            
        Returns:
            Validated and trimmed string
            
        Raises:
            ValidationException: If validation fails
        """
        if not value:
            if min_length > 0:
                raise ValidationException(f"{field_name} is required")
            return ""
        
        value = str(value).strip()
        
        # Length validation
        if len(value) < min_length:
            raise ValidationException(
                f"{field_name} too short (minimum {min_length} characters)"
            )
        if len(value) > max_length:
            raise ValidationException(
                f"{field_name} too long (maximum {max_length} characters)"
            )
        
        # Pattern validation
        if pattern and not re.match(pattern, value):
            raise ValidationException(
                f"{field_name} format is invalid"
            )
        
        # Allowed characters validation
        if allowed_chars:
            for char in value:
                if char not in allowed_chars:
                    raise ValidationException(
                        f"{field_name} contains invalid character: '{char}'"
                    )
        
        return value
    
    @staticmethod
    def validate_slug(slug: str, field_name: str = "slug") -> str:
        """
        Validate URL-friendly slug.
        
        Args:
            slug: Slug to validate
            field_name: Field name for error messages
            
        Returns:
            Validated slug
            
        Raises:
            ValidationException: If slug is invalid
        """
        if not slug:
            raise ValidationException(f"{field_name} is required")
        
        slug = slug.lower().strip()
        
        # Check format (letters, numbers, hyphens, underscores)
        if not re.match(r'^[a-z0-9-_]+$', slug):
            raise ValidationException(
                f"{field_name} must contain only lowercase letters, numbers, hyphens, and underscores"
            )
        
        # Check length
        if len(slug) < 2:
            raise ValidationException(f"{field_name} too short (minimum 2 characters)")
        if len(slug) > 50:
            raise ValidationException(f"{field_name} too long (maximum 50 characters)")
        
        # Check for reserved slugs
        reserved = ['admin', 'api', 'root', 'system', 'public', 'private']
        if slug in reserved:
            raise ValidationException(f"{field_name} '{slug}' is reserved")
        
        return slug
    
    # ========== Cache Management ==========
    
    def clear_cache(self, pattern: Optional[str] = None):
        """
        Clear service cache.
        
        Args:
            pattern: Optional pattern to match cache keys
        """
        if pattern:
            keys_to_clear = [
                k for k in self._cache.keys()
                if pattern in k
            ]
            for key in keys_to_clear:
                del self._cache[key]
            logger.debug(f"Cleared {len(keys_to_clear)} cache entries matching '{pattern}'")
        else:
            self._cache.clear()
            logger.debug("Cleared all cache entries")
    
    def get_cached(self, key: str) -> Optional[Any]:
        """
        Get value from cache.
        
        Args:
            key: Cache key
            
        Returns:
            Cached value or None
        """
        return self._cache.get(key)
    
    def set_cached(self, key: str, value: Any, ttl_seconds: Optional[int] = None):
        """
        Set value in cache.
        
        Args:
            key: Cache key
            value: Value to cache
            ttl_seconds: Time to live in seconds (not implemented yet)
        """
        self._cache[key] = value
        # TODO: Implement TTL support with expiration
    
    # ========== Logging Helpers ==========
    
    def log_operation_start(self, operation: str, **context):
        """
        Log the start of an operation with context.
        
        Args:
            operation: Operation name
            **context: Additional context to log
        """
        logger.info(
            f"Starting {operation}",
            extra={
                'operation': operation,
                'service': self.__class__.__name__,
                'user_id': str(self.current_user_id) if self.current_user_id else None,
                'request_id': self.request_id,
                **context
            }
        )
    
    def log_operation_success(self, operation: str, **context):
        """
        Log successful operation completion.
        
        Args:
            operation: Operation name
            **context: Additional context to log
        """
        logger.info(
            f"Completed {operation} successfully",
            extra={
                'operation': operation,
                'service': self.__class__.__name__,
                'status': 'success',
                **context
            }
        )
    
    def log_operation_error(self, operation: str, error: Exception, **context):
        """
        Log operation error with full context.
        
        Args:
            operation: Operation name
            error: Exception that occurred
            **context: Additional context to log
        """
        logger.error(
            f"Failed {operation}: {str(error)}",
            extra={
                'operation': operation,
                'service': self.__class__.__name__,
                'status': 'error',
                'error_type': type(error).__name__,
                'error_message': str(error),
                **context
            },
            exc_info=True
        )
    
    # ========== Lifecycle Management ==========
    
    async def startup(self):
        """
        Service startup hook.
        
        Override this method to perform initialization tasks
        when the service starts.
        """
        logger.info(
            f"{self.__class__.__name__} startup",
            extra={
                'service': self.__class__.__name__,
                'user_id': str(self.current_user_id) if self.current_user_id else None
            }
        )
    
    async def shutdown(self):
        """
        Service shutdown hook.
        
        Override this method to perform cleanup tasks
        when the service stops.
        """
        logger.info(
            f"{self.__class__.__name__} shutdown",
            extra={'service': self.__class__.__name__}
        )
        
        # Clear caches
        self.clear_cache()
        self._rate_limit_cache.clear()
        
        # Close session if owned
        if self.session and hasattr(self.session, 'close'):
            await self.session.close()
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform service health check.
        
        Override this method to provide custom health checks.
        
        Returns:
            Health status dictionary
        """
        return {
            'status': 'healthy',
            'service': self.__class__.__name__,
            'cache_size': len(self._cache),
            'rate_limit_keys': len(self._rate_limit_cache)
        }
    
    def inject_dependencies(self, dependencies: Dict[str, Any]):
        """
        Inject service dependencies.
        
        Override this method if your service needs dependencies.
        
        Args:
            dependencies: Dict[str, Any]ionary of dependency name to instance
        """
        pass
    
    # ========== Abstract Methods ==========
    
    @abstractmethod
    def get_service_name(self) -> str:
        """
        Get service name for logging and identification.
        
        Returns:
            Service name
        """
        pass