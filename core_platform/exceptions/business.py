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

class ForbiddenException(BusinessException):
    """Raised when action is forbidden"""

    def __init__(self, message: str = "Forbidden"):
        super().__init__(message=message, code="FORBIDDEN")
