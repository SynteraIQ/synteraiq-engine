"""
Centralized error codes and error handling utilities for services.

This module provides:
- Standardized error codes for consistency across services
- Error mapping utilities
- Common error response patterns
"""

from enum import Enum
from typing import Dict, Any, Optional


class ErrorCode(Enum):
    """Standard error codes for service layer."""

    # System errors (5xx equivalent)
    SYSTEM_ERROR = "SYSTEM_ERROR"
    DATABASE_ERROR = "DATABASE_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    TIMEOUT_ERROR = "TIMEOUT_ERROR"

    # Validation errors (4xx equivalent)
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_INPUT = "INVALID_INPUT"
    MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
    INVALID_FORMAT = "INVALID_FORMAT"
    CONSTRAINT_VIOLATION = "CONSTRAINT_VIOLATION"

    # Resource errors
    NOT_FOUND = "NOT_FOUND"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    DUPLICATE_RESOURCE = "DUPLICATE_RESOURCE"
    RESOURCE_LOCKED = "RESOURCE_LOCKED"
    RESOURCE_EXPIRED = "RESOURCE_EXPIRED"

    # Authentication/Authorization errors
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    AUTHORIZATION_FAILED = "AUTHORIZATION_FAILED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    INSUFFICIENT_PERMISSIONS = "INSUFFICIENT_PERMISSIONS"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED"

    # Business logic errors
    BUSINESS_RULE_VIOLATION = "BUSINESS_RULE_VIOLATION"
    INVALID_STATE = "INVALID_STATE"
    OPERATION_NOT_ALLOWED = "OPERATION_NOT_ALLOWED"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"

    # User-specific errors
    USER_NOT_FOUND = "USER_NOT_FOUND"
    USER_ALREADY_EXISTS = "USER_ALREADY_EXISTS"
    DUPLICATE_EMAIL = "DUPLICATE_EMAIL"
    USER_INACTIVE = "USER_INACTIVE"
    USER_SUSPENDED = "USER_SUSPENDED"

    # Role-specific errors
    ROLE_NOT_FOUND = "ROLE_NOT_FOUND"
    ROLE_ALREADY_EXISTS = "ROLE_ALREADY_EXISTS"
    DUPLICATE_ROLE = "DUPLICATE_ROLE"
    ROLE_ALREADY_ASSIGNED = "ROLE_ALREADY_ASSIGNED"
    ROLE_NOT_ASSIGNED = "ROLE_NOT_ASSIGNED"
    SYSTEM_ROLE_IMMUTABLE = "SYSTEM_ROLE_IMMUTABLE"

    # Department-specific errors
    DEPARTMENT_NOT_FOUND = "DEPARTMENT_NOT_FOUND"
    DEPARTMENT_ALREADY_EXISTS = "DEPARTMENT_ALREADY_EXISTS"
    DUPLICATE_DEPARTMENT_CODE = "DUPLICATE_DEPARTMENT_CODE"
    DEPARTMENT_HAS_CHILDREN = "DEPARTMENT_HAS_CHILDREN"
    CIRCULAR_HIERARCHY = "CIRCULAR_HIERARCHY"

    # Workspace-specific errors
    WORKSPACE_NOT_FOUND = "WORKSPACE_NOT_FOUND"
    WORKSPACE_ALREADY_EXISTS = "WORKSPACE_ALREADY_EXISTS"
    DUPLICATE_WORKSPACE_SLUG = "DUPLICATE_WORKSPACE_SLUG"
    WORKSPACE_SETUP_FAILED = "WORKSPACE_SETUP_FAILED"
    DOMAIN_ALREADY_SETUP = "DOMAIN_ALREADY_SETUP"
    TEMPLATES_ALREADY_EXIST = "TEMPLATES_ALREADY_EXIST"

    # Membership errors
    MEMBERSHIP_NOT_FOUND = "MEMBERSHIP_NOT_FOUND"
    MEMBERSHIP_ALREADY_EXISTS = "MEMBERSHIP_ALREADY_EXISTS"
    USER_ALREADY_MEMBER = "USER_ALREADY_MEMBER"
    USER_NOT_MEMBER = "USER_NOT_MEMBER"

    # Workflow errors
    WORKFLOW_NOT_FOUND = "WORKFLOW_NOT_FOUND"
    WORKFLOW_ALREADY_EXISTS = "WORKFLOW_ALREADY_EXISTS"
    WORKFLOW_INVALID_STATE = "WORKFLOW_INVALID_STATE"
    WORKFLOW_EXECUTION_ERROR = "WORKFLOW_EXECUTION_ERROR"


class ErrorSeverity(Enum):
    """Error severity levels for logging and monitoring."""
    CRITICAL = "critical"  # System failures requiring immediate attention
    ERROR = "error"        # Operational errors that prevented completion
    WARNING = "warning"    # Issues that were handled but should be monitored
    INFO = "info"          # Informational messages about expected failures


def get_error_metadata(
    error_code: ErrorCode,
    context: Optional[Dict[str, Any]] = None,
    details: Optional[str] = None
) -> Dict[str, Any]:
    """
    Generate standardized error metadata.

    Args:
        error_code: The error code enum value
        context: Additional context data (IDs, field names, etc.)
        details: Human-readable error details

    Returns:
        Standardized error metadata dictionary
    """
    metadata = {
        "error_code": error_code.value,
        "error_type": error_code.name,
        "timestamp": None  # Will be set by logging system
    }

    if context:
        metadata["context"] = context

    if details:
        metadata["details"] = details[:500]  # Truncate for security

    return metadata


def get_error_message(error_code: ErrorCode) -> str:
    """
    Get user-friendly error message for an error code.

    Args:
        error_code: The error code enum value

    Returns:
        User-friendly error message
    """
    ERROR_MESSAGES = {
        # System errors
        ErrorCode.SYSTEM_ERROR: "An unexpected system error occurred",
        ErrorCode.DATABASE_ERROR: "Database operation failed",
        ErrorCode.NETWORK_ERROR: "Network operation failed",
        ErrorCode.SERVICE_UNAVAILABLE: "Service is temporarily unavailable",
        ErrorCode.TIMEOUT_ERROR: "Operation timed out",

        # Validation errors
        ErrorCode.VALIDATION_ERROR: "Input validation failed",
        ErrorCode.INVALID_INPUT: "Invalid input provided",
        ErrorCode.MISSING_REQUIRED_FIELD: "Required field is missing",
        ErrorCode.INVALID_FORMAT: "Invalid format provided",
        ErrorCode.CONSTRAINT_VIOLATION: "Data constraint violation",

        # Resource errors
        ErrorCode.NOT_FOUND: "Resource not found",
        ErrorCode.ALREADY_EXISTS: "Resource already exists",
        ErrorCode.DUPLICATE_RESOURCE: "Duplicate resource detected",
        ErrorCode.RESOURCE_LOCKED: "Resource is locked",
        ErrorCode.RESOURCE_EXPIRED: "Resource has expired",

        # Authentication/Authorization
        ErrorCode.AUTHENTICATION_FAILED: "Authentication failed",
        ErrorCode.AUTHORIZATION_FAILED: "Authorization failed",
        ErrorCode.TOKEN_EXPIRED: "Token has expired",
        ErrorCode.INVALID_CREDENTIALS: "Invalid credentials provided",
        ErrorCode.INSUFFICIENT_PERMISSIONS: "Insufficient permissions",
        ErrorCode.ACCOUNT_LOCKED: "Account is locked",
        ErrorCode.ACCOUNT_SUSPENDED: "Account is suspended",

        # Business logic
        ErrorCode.BUSINESS_RULE_VIOLATION: "Business rule violation",
        ErrorCode.INVALID_STATE: "Invalid state for operation",
        ErrorCode.OPERATION_NOT_ALLOWED: "Operation not allowed",
        ErrorCode.QUOTA_EXCEEDED: "Quota exceeded",
        ErrorCode.RATE_LIMIT_EXCEEDED: "Rate limit exceeded",

        # User-specific
        ErrorCode.USER_NOT_FOUND: "User not found",
        ErrorCode.USER_ALREADY_EXISTS: "User already exists",
        ErrorCode.DUPLICATE_EMAIL: "Email address already registered",
        ErrorCode.USER_INACTIVE: "User account is inactive",
        ErrorCode.USER_SUSPENDED: "User account is suspended",

        # Role-specific
        ErrorCode.ROLE_NOT_FOUND: "Role not found",
        ErrorCode.ROLE_ALREADY_EXISTS: "Role already exists",
        ErrorCode.DUPLICATE_ROLE: "Duplicate role detected",
        ErrorCode.ROLE_ALREADY_ASSIGNED: "Role is already assigned to user",
        ErrorCode.ROLE_NOT_ASSIGNED: "Role is not assigned to user",
        ErrorCode.SYSTEM_ROLE_IMMUTABLE: "System role cannot be modified",

        # Department-specific
        ErrorCode.DEPARTMENT_NOT_FOUND: "Department not found",
        ErrorCode.DEPARTMENT_ALREADY_EXISTS: "Department already exists",
        ErrorCode.DUPLICATE_DEPARTMENT_CODE: "Department code already exists",
        ErrorCode.DEPARTMENT_HAS_CHILDREN: "Cannot delete department with child departments",
        ErrorCode.CIRCULAR_HIERARCHY: "Circular hierarchy detected",

        # Workspace-specific
        ErrorCode.WORKSPACE_NOT_FOUND: "Workspace not found",
        ErrorCode.WORKSPACE_ALREADY_EXISTS: "Workspace already exists",
        ErrorCode.DUPLICATE_WORKSPACE_SLUG: "Workspace slug already exists",
        ErrorCode.WORKSPACE_SETUP_FAILED: "Workspace setup failed",
        ErrorCode.DOMAIN_ALREADY_SETUP: "Domain already configured for workspace",
        ErrorCode.TEMPLATES_ALREADY_EXIST: "Workflow templates already exist",

        # Membership
        ErrorCode.MEMBERSHIP_NOT_FOUND: "Membership not found",
        ErrorCode.MEMBERSHIP_ALREADY_EXISTS: "Membership already exists",
        ErrorCode.USER_ALREADY_MEMBER: "User is already a member",
        ErrorCode.USER_NOT_MEMBER: "User is not a member",

        # Workflow
        ErrorCode.WORKFLOW_NOT_FOUND: "Workflow not found",
        ErrorCode.WORKFLOW_ALREADY_EXISTS: "Workflow already exists",
        ErrorCode.WORKFLOW_INVALID_STATE: "Invalid workflow state",
        ErrorCode.WORKFLOW_EXECUTION_ERROR: "Workflow execution failed",
    }

    return ERROR_MESSAGES.get(error_code, "An error occurred")


def determine_severity(error_code: ErrorCode) -> ErrorSeverity:
    """
    Determine the severity level for an error code.

    Args:
        error_code: The error code enum value

    Returns:
        Appropriate severity level
    """
    # Critical errors that need immediate attention
    CRITICAL_ERRORS = {
        ErrorCode.SYSTEM_ERROR,
        ErrorCode.DATABASE_ERROR,
        ErrorCode.SERVICE_UNAVAILABLE,
    }

    # Warning level errors (expected failures)
    WARNING_ERRORS = {
        ErrorCode.NOT_FOUND,
        ErrorCode.ALREADY_EXISTS,
        ErrorCode.DUPLICATE_RESOURCE,
        ErrorCode.VALIDATION_ERROR,
        ErrorCode.INVALID_INPUT,
        ErrorCode.AUTHENTICATION_FAILED,
        ErrorCode.INSUFFICIENT_PERMISSIONS,
    }

    if error_code in CRITICAL_ERRORS:
        return ErrorSeverity.CRITICAL
    elif error_code in WARNING_ERRORS:
        return ErrorSeverity.WARNING
    else:
        return ErrorSeverity.ERROR


# Convenience functions for common error patterns

def validation_error_metadata(field: str, value: Any = None, message: str = None) -> Dict[str, Any]:
    """Generate metadata for validation errors."""
    return get_error_metadata(
        ErrorCode.VALIDATION_ERROR,
        context={"field": field, "value": str(value)[:100] if value else None},
        details=message
    )


def not_found_metadata(resource_type: str, resource_id: Any) -> Dict[str, Any]:
    """Generate metadata for not found errors."""
    return get_error_metadata(
        ErrorCode.NOT_FOUND,
        context={"resource_type": resource_type, "resource_id": str(resource_id)}
    )


def duplicate_error_metadata(resource_type: str, field: str, value: Any) -> Dict[str, Any]:
    """Generate metadata for duplicate resource errors."""
    return get_error_metadata(
        ErrorCode.DUPLICATE_RESOURCE,
        context={
            "resource_type": resource_type,
            "field": field,
            "value": str(value)[:100]
        }
    )


def system_error_metadata(exception: Exception, operation: str = None) -> Dict[str, Any]:
    """Generate metadata for system errors."""
    return get_error_metadata(
        ErrorCode.SYSTEM_ERROR,
        context={
            "exception_type": type(exception).__name__,
            "operation": operation
        },
        details=str(exception)[:500]
    )