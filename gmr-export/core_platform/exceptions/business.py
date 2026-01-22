"""Business logic exceptions"""

from typing import Optional, Dict, Any, List

class BusinessException(Exception):
    """Base exception for business logic errors"""

    def __init__(
        self,
        message: str,
        code: str = "BUSINESS_ERROR",
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(self.message)

class ValidationException(BusinessException):
    """Raised when validation fails"""

    def __init__(self, message: str, field: Optional[str] = None):
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details={"field": field} if field else {}
        )

class ResourceNotFoundException(BusinessException):
    """Raised when a resource is not found"""

    def __init__(self, message: str, resource_type: Optional[str] = None):
        super().__init__(
            message=message,
            code="RESOURCE_NOT_FOUND",
            details={"resource_type": resource_type} if resource_type else {}
        )

class DuplicateResourceException(BusinessException):
    """Raised when trying to create a duplicate resource"""

    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        suggestions: Optional[List[str]] = None
    ):
        details = {}
        if field:
            details["field"] = field
        if suggestions:
            details["suggestions"] = suggestions

        super().__init__(
            message=message,
            code="DUPLICATE_RESOURCE",
            details=details
        )

class LimitExceededException(BusinessException):
    """Raised when a limit is exceeded"""

    def __init__(
        self,
        message: str,
        limit_type: Optional[str] = None,
        current: Optional[int] = None,
        limit: Optional[int] = None
    ):
        details = {}
        if limit_type:
            details["limit_type"] = limit_type
        if current is not None:
            details["current"] = current
        if limit is not None:
            details["limit"] = limit

        super().__init__(
            message=message,
            code="LIMIT_EXCEEDED",
            details=details
        )

class UnauthorizedException(BusinessException):
    """Raised when user is not authorized"""

    def __init__(self, message: str = "Unauthorized"):
        super().__init__(message=message, code="UNAUTHORIZED")

class AuthenticationException(BusinessException):
    """Raised when authentication fails"""

    def __init__(
        self,
        message: str = "Authentication failed",
        code: str = "AUTHENTICATION_FAILED",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message=message, code=code, details=details or {})

class ForbiddenException(BusinessException):
    """Raised when action is forbidden"""

    def __init__(self, message: str = "Forbidden"):
        super().__init__(message=message, code="FORBIDDEN")

class DatabaseException(BusinessException):
    """Raised when database operation fails"""

    def __init__(self, message: str, operation: Optional[str] = None):
        super().__init__(
            message=message,
            code="DATABASE_ERROR",
            details={"operation": operation} if operation else {}
        )

class TransactionException(BusinessException):
    """Raised when transaction fails"""

    def __init__(self, message: str, transaction_name: Optional[str] = None):
        super().__init__(
            message=message,
            code="TRANSACTION_ERROR",
            details={"transaction": transaction_name} if transaction_name else {}
        )

class RateLimitException(BusinessException):
    """Raised when rate limit is exceeded"""

    def __init__(
        self,
        message: str = "Rate limit exceeded",
        limit: Optional[int] = None,
        window_seconds: Optional[int] = None
    ):
        details = {}
        if limit is not None:
            details["limit"] = limit
        if window_seconds is not None:
            details["window_seconds"] = window_seconds
            
        super().__init__(
            message=message,
            code="RATE_LIMIT_EXCEEDED",
            details=details
        )

class AuditException(BusinessException):
    """Raised when audit operation fails"""

    def __init__(self, message: str, entity_type: Optional[str] = None):
        super().__init__(
            message=message,
            code="AUDIT_ERROR",
            details={"entity_type": entity_type} if entity_type else {}
        )

class ExternalServiceException(BusinessException):
    """Raised when external service operation fails"""

    def __init__(
        self, 
        message: str, 
        service_name: Optional[str] = None,
        status_code: Optional[int] = None
    ):
        details = {}
        if service_name:
            details["service_name"] = service_name
        if status_code is not None:
            details["status_code"] = status_code
            
        super().__init__(
            message=message,
            code="EXTERNAL_SERVICE_ERROR",
            details=details
        )
