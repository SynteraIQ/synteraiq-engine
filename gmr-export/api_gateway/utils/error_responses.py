"""
Standardized API Error Response Utilities

Provides consistent error response formatting across all API endpoints
with proper error codes, messages, and structured details.
"""

from typing import Any, Dict, Optional, List, Union
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException, status


class ErrorCode:
    """Standard error codes for consistent API responses."""
    
    # Authentication & Authorization
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    ACCESS_DENIED = "ACCESS_DENIED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    
    # Validation Errors
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_INPUT = "INVALID_INPUT"
    MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
    INVALID_UUID_FORMAT = "INVALID_UUID_FORMAT"
    
    # Resource Errors
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    DUPLICATE_RESOURCE = "DUPLICATE_RESOURCE"
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"
    
    # RBAC Specific
    ROLE_NOT_FOUND = "ROLE_NOT_FOUND"
    PERMISSION_NOT_FOUND = "PERMISSION_NOT_FOUND"
    USER_ROLE_EXISTS = "USER_ROLE_EXISTS"
    INVALID_SCOPE = "INVALID_SCOPE"
    
    # System Errors
    INTERNAL_ERROR = "INTERNAL_ERROR"
    DATABASE_ERROR = "DATABASE_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


class APIErrorResponse:
    """Utility class for creating standardized error responses."""
    
    @staticmethod
    def create_error_detail(
        code: str,
        message: str,
        details: Optional[Union[Dict[str, Any], List[str], str]] = None,
        field: Optional[str] = None,
        suggestions: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Create a standardized error detail structure.
        
        Args:
            code: Error code from ErrorCode class
            message: Human-readable error message
            details: Additional error details
            field: Specific field that caused the error
            suggestions: Suggested solutions or alternatives
            
        Returns:
            Structured error detail dictionary
        """
        error_detail = {
            "code": code,
            "message": message,
            "timestamp": datetime.utcnow().isoformat(),
            "request_id": str(uuid4())[:8]  # Short request ID for tracing
        }
        
        if details is not None:
            error_detail["details"] = details
            
        if field is not None:
            error_detail["field"] = field
            
        if suggestions is not None:
            error_detail["suggestions"] = suggestions
            
        return error_detail
    
    @staticmethod
    def validation_error(
        message: str,
        field: Optional[str] = None,
        details: Optional[Any] = None,
        suggestions: Optional[List[str]] = None
    ) -> HTTPException:
        """Create a standardized validation error."""
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=APIErrorResponse.create_error_detail(
                code=ErrorCode.VALIDATION_ERROR,
                message=message,
                field=field,
                details=details,
                suggestions=suggestions
            )
        )
    
    @staticmethod
    def not_found_error(
        resource: str,
        resource_id: Optional[str] = None,
        suggestions: Optional[List[str]] = None
    ) -> HTTPException:
        """Create a standardized not found error."""
        message = f"{resource} not found"
        if resource_id:
            message += f": {resource_id}"
            
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=APIErrorResponse.create_error_detail(
                code=ErrorCode.RESOURCE_NOT_FOUND,
                message=message,
                details={"resource_type": resource, "resource_id": resource_id},
                suggestions=suggestions
            )
        )
    
    @staticmethod
    def duplicate_error(
        resource: str,
        field: str,
        value: str,
        suggestions: Optional[List[str]] = None
    ) -> HTTPException:
        """Create a standardized duplicate resource error."""
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=APIErrorResponse.create_error_detail(
                code=ErrorCode.DUPLICATE_RESOURCE,
                message=f"{resource} already exists",
                field=field,
                details={"resource_type": resource, "field": field, "value": value},
                suggestions=suggestions
            )
        )
    
    @staticmethod
    def permission_denied_error(
        permission: str,
        context: Optional[str] = None
    ) -> HTTPException:
        """Create a standardized permission denied error."""
        message = f"Permission denied: {permission}"
        if context:
            message += f" in {context}"
            
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=APIErrorResponse.create_error_detail(
                code=ErrorCode.PERMISSION_DENIED,
                message=message,
                details={"permission": permission, "context": context}
            )
        )
    
    @staticmethod
    def internal_error(
        message: str = "An internal error occurred",
        details: Optional[Any] = None,
        error_id: Optional[str] = None
    ) -> HTTPException:
        """Create a standardized internal server error."""
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=APIErrorResponse.create_error_detail(
                code=ErrorCode.INTERNAL_ERROR,
                message=message,
                details={
                    "error_id": error_id or str(uuid4())[:8],
                    "additional_details": details
                }
            )
        )
    
    @staticmethod
    def invalid_uuid_error(field: str, value: str) -> HTTPException:
        """Create a standardized invalid UUID format error."""
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=APIErrorResponse.create_error_detail(
                code=ErrorCode.INVALID_UUID_FORMAT,
                message=f"Invalid UUID format for {field}",
                field=field,
                details={"provided_value": value},
                suggestions=["Provide a valid UUID in format: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"]
            )
        )


class RBACErrorResponse:
    """Specialized error responses for RBAC operations."""
    
    @staticmethod
    def role_not_found(role_id: str) -> HTTPException:
        """Role not found error."""
        return APIErrorResponse.not_found_error(
            resource="Role",
            resource_id=role_id,
            suggestions=["Check if the role ID is correct", "Verify the role exists in the system"]
        )
    
    @staticmethod
    def permission_not_found(permission_key: str) -> HTTPException:
        """Permission not found error."""
        return APIErrorResponse.not_found_error(
            resource="Permission",
            resource_id=permission_key,
            suggestions=[
                "Check the permission key format (resource.action)",
                "Verify the permission is registered in the system"
            ]
        )
    
    @staticmethod
    def user_role_exists(user_email: str, role_name: str, scope: str) -> HTTPException:
        """User already has role error."""
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=APIErrorResponse.create_error_detail(
                code=ErrorCode.USER_ROLE_EXISTS,
                message=f"User already has role '{role_name}' in {scope} scope",
                details={
                    "user_email": user_email,
                    "role_name": role_name,
                    "scope": scope
                },
                suggestions=[
                    "Remove the existing role assignment first",
                    "Use a different scope if appropriate"
                ]
            )
        )
    
    @staticmethod
    def invalid_scope(scope: str, valid_scopes: List[str]) -> HTTPException:
        """Invalid scope error."""
        return APIErrorResponse.validation_error(
            message=f"Invalid scope: {scope}",
            field="scope",
            details={
                "provided_scope": scope,
                "valid_scopes": valid_scopes
            }
        )


# Convenience functions for common patterns
def handle_service_result_error(result, default_message: str = "Operation failed") -> HTTPException:
    """
    Convert a ServiceResult error into a standardized HTTPException.
    
    Args:
        result: ServiceResult with error status
        default_message: Default message if none in result
        
    Returns:
        HTTPException with standardized error format
    """
    if not result or result.success:
        return APIErrorResponse.internal_error("Invalid error result provided")
    
    message = result.message or default_message
    
    # Map common error types
    if "NOT_FOUND" in str(result.errors):
        return APIErrorResponse.not_found_error(
            resource="Resource",
            details=result.errors
        )
    elif "DUPLICATE" in str(result.errors):
        return APIErrorResponse.duplicate_error(
            resource="Resource",
            field="identifier",
            value="unknown",
            suggestions=["Use a different identifier"]
        )
    elif "VALIDATION" in str(result.errors):
        return APIErrorResponse.validation_error(
            message=message,
            details=result.errors
        )
    else:
        return APIErrorResponse.internal_error(
            message=message,
            details=result.errors
        )