"""
Exception Handler Dependency

Centralized exception handling for clean routers.
Converts all exceptions to appropriate HTTP responses.
"""

from typing import Optional, Dict, Any, Callable, Type
from functools import wraps
import traceback
import logging

from fastapi import HTTPException, status, Request, Depends
from sqlalchemy.exc import IntegrityError, DataError, OperationalError, SQLAlchemyError
from pydantic import ValidationError

from api_gateway.dependencies.common import get_request_id
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException,
    UnauthorizedException,
    ForbiddenException,
    BusinessException
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ExceptionHandler:
    """
    Centralized exception handling for API endpoints.
    
    Features:
    - Consistent error responses
    - User-friendly error messages
    - Detailed logging
    - Support for different exception types
    
    Usage:
        @router.post("/endpoint")
        async def endpoint(
            handler: ExceptionHandler = Depends()
        ):
            return await handler.handle(
                operation_name="create_resource",
                operation=service.create,
                data=data
            )
    """
    
    def __init__(self, request_id: str = Depends(get_request_id)):
        self.request_id = request_id
        self.logger = logger
    
    async def handle(
        self,
        operation_name: str,
        operation: Callable,
        *args,
        **kwargs
    ) -> Any:
        """
        Execute an operation with exception handling.
        
        Args:
            operation_name: Name for logging
            operation: Async function to execute
            *args, **kwargs: Arguments for the operation
            
        Returns:
            Result from the operation
            
        Raises:
            HTTPException with appropriate status and message
        """
        try:
            result = await operation(*args, **kwargs)
            return result
            
        except HTTPException:
            # Re-raise HTTP exceptions as-is
            raise
            
        except ValidationException as e:
            self._log_warning(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=self._format_validation_error(e)
            )
            
        except ResourceNotFoundException as e:
            self._log_warning(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=self._format_not_found_error(e)
            )
            
        except DuplicateResourceException as e:
            self._log_warning(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=self._format_duplicate_error(e)
            )
            
        except UnauthorizedException as e:
            self._log_warning(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=self._format_auth_error(e)
            )
            
        except ForbiddenException as e:
            self._log_warning(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=self._format_forbidden_error(e)
            )
            
        except BusinessException as e:
            self._log_warning(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=self._format_business_error(e)
            )
            
        except ValidationError as e:
            # Pydantic validation error
            self._log_warning(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=self._format_pydantic_error(e)
            )
            
        except IntegrityError as e:
            self._log_error(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=self._format_integrity_error(e)
            )
            
        except DataError as e:
            self._log_error(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=self._format_data_error(e)
            )
            
        except OperationalError as e:
            self._log_error(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=self._format_operational_error(e)
            )
            
        except SQLAlchemyError as e:
            self._log_error(operation_name, e)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=self._format_database_error(e)
            )
            
        except Exception as e:
            self._log_error(operation_name, e, include_traceback=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=self._format_generic_error(e)
            )
    
    def wrap(self, operation_name: str):
        """
        Decorator version for cleaner syntax.
        
        Usage:
            @handler.wrap("create_resource")
            async def create_resource(data):
                return await service.create(data)
        """
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            async def wrapper(*args, **kwargs):
                return await self.handle(operation_name, func, *args, **kwargs)
            return wrapper
        return decorator
    
    # Error formatting methods
    
    def _format_validation_error(self, e: ValidationException) -> Dict[str, Any]:
        """Format validation exception."""
        return {
            "message": str(e) or "Validation failed. Please check your input.",
            "code": "VALIDATION_ERROR",
            "field": getattr(e, 'field', None),
            "request_id": self.request_id
        }
    
    def _format_not_found_error(self, e: ResourceNotFoundException) -> Dict[str, Any]:
        """Format not found exception."""
        return {
            "message": str(e) or "The requested resource was not found.",
            "code": "NOT_FOUND",
            "resource": getattr(e, 'resource_type', None),
            "request_id": self.request_id
        }
    
    def _format_duplicate_error(self, e: DuplicateResourceException) -> Dict[str, Any]:
        """Format duplicate resource exception."""
        return {
            "message": str(e) or "A resource with these details already exists.",
            "code": "DUPLICATE_RESOURCE",
            "field": getattr(e, 'field', None),
            "request_id": self.request_id
        }
    
    def _format_auth_error(self, e: UnauthorizedException) -> Dict[str, Any]:
        """Format authentication error."""
        return {
            "message": str(e) or "Authentication required. Please log in.",
            "code": "UNAUTHORIZED",
            "request_id": self.request_id
        }
    
    def _format_forbidden_error(self, e: ForbiddenException) -> Dict[str, Any]:
        """Format authorization error."""
        return {
            "message": str(e) or "You don't have permission to perform this action.",
            "code": "FORBIDDEN",
            "required_permission": getattr(e, 'permission', None),
            "request_id": self.request_id
        }
    
    def _format_business_error(self, e: BusinessException) -> Dict[str, Any]:
        """Format business rule violation."""
        return {
            "message": str(e) or "Business rule violation.",
            "code": "BUSINESS_RULE_VIOLATION",
            "rule": getattr(e, 'rule', None),
            "request_id": self.request_id
        }
    
    def _format_pydantic_error(self, e: ValidationError) -> Dict[str, Any]:
        """Format Pydantic validation error."""
        errors = []
        for error in e.errors():
            errors.append({
                "field": ".".join(str(loc) for loc in error["loc"]),
                "message": error["msg"],
                "type": error["type"]
            })
        
        return {
            "message": "Request validation failed",
            "code": "VALIDATION_ERROR",
            "errors": errors,
            "request_id": self.request_id
        }
    
    def _format_integrity_error(self, e: IntegrityError) -> Dict[str, Any]:
        """Format database integrity error."""
        error_str = str(e.orig) if hasattr(e, 'orig') else str(e)
        error_lower = error_str.lower()
        
        if "duplicate" in error_lower or "unique" in error_lower:
            message = "A record with these details already exists."
            if "email" in error_lower:
                message = "This email address is already registered."
            elif "name" in error_lower:
                message = "This name is already in use."
        elif "foreign key" in error_lower:
            message = "Related record not found. Please verify your references."
        elif "not null" in error_lower:
            message = "Required information is missing."
        else:
            message = "Data constraint violation. Please check your input."
        
        return {
            "message": message,
            "code": "INTEGRITY_ERROR",
            "request_id": self.request_id
        }
    
    def _format_data_error(self, e: DataError) -> Dict[str, Any]:
        """Format database data error."""
        return {
            "message": "Invalid data format. Please check your input.",
            "code": "DATA_ERROR",
            "request_id": self.request_id
        }
    
    def _format_operational_error(self, e: OperationalError) -> Dict[str, Any]:
        """Format database operational error."""
        return {
            "message": "Service temporarily unavailable. Please try again later.",
            "code": "SERVICE_UNAVAILABLE",
            "request_id": self.request_id
        }
    
    def _format_database_error(self, e: SQLAlchemyError) -> Dict[str, Any]:
        """Format generic database error."""
        return {
            "message": "A database error occurred. Please try again.",
            "code": "DATABASE_ERROR",
            "request_id": self.request_id
        }
    
    def _format_generic_error(self, e: Exception) -> Dict[str, Any]:
        """Format generic exception."""
        return {
            "message": "An unexpected error occurred. Please try again or contact support.",
            "code": "INTERNAL_ERROR",
            "request_id": self.request_id
        }
    
    # Logging methods
    
    def _log_warning(self, operation: str, exception: Exception):
        """Log warning-level exceptions."""
        self.logger.warning(
            f"{operation} failed: {type(exception).__name__}: {str(exception)}",
            extra={
                "request_id": self.request_id,
                "operation": operation,
                "exception_type": type(exception).__name__
            }
        )
    
    def _log_error(self, operation: str, exception: Exception, include_traceback: bool = False):
        """Log error-level exceptions."""
        extra = {
            "request_id": self.request_id,
            "operation": operation,
            "exception_type": type(exception).__name__
        }
        
        if include_traceback:
            extra["traceback"] = traceback.format_exc()
        
        self.logger.error(
            f"{operation} failed with error: {type(exception).__name__}: {str(exception)}",
            extra=extra,
            exc_info=include_traceback
        )


def get_exception_handler() -> ExceptionHandler:
    """Dependency to get exception handler."""
    return ExceptionHandler()


# Convenience decorator for routes
def handle_exceptions(operation_name: Optional[str] = None):
    """
    Decorator to handle exceptions in route handlers.
    
    Usage:
        @router.post("/endpoint")
        @handle_exceptions("create_resource")
        async def create_resource(data: dict):
            # No try/catch needed
            return await service.create(data)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Get or create handler
            handler = ExceptionHandler(request_id="decorator")
            op_name = operation_name or func.__name__
            
            return await handler.handle(op_name, func, *args, **kwargs)
        
        return wrapper
    return decorator