"""
Centralized exception handlers for consistent error responses.

Provides standardized error handling across all API endpoints.
"""

import logging
from typing import Optional
from uuid import uuid4

from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from core_platform.exceptions.business import (
    BusinessException,
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException,
    UnauthorizedException,
    ForbiddenException,
    DatabaseException,
    RateLimitException
)
from api_gateway.contracts.v1.base import ErrorResponse, ValidationErrorDetail

logger = logging.getLogger(__name__)


def get_request_id(request: Request) -> str:
    """Get or generate request ID."""
    return getattr(request.state, 'request_id', str(uuid4()))


async def business_exception_handler(request: Request, exc: BusinessException) -> JSONResponse:
    """
    Handle business logic exceptions with structured responses.
    
    Maps business exceptions to appropriate HTTP status codes.
    """
    request_id = get_request_id(request)
    
    # Map exception types to status codes
    status_map = {
        ValidationException: status.HTTP_422_UNPROCESSABLE_ENTITY,
        ResourceNotFoundException: status.HTTP_404_NOT_FOUND,
        DuplicateResourceException: status.HTTP_409_CONFLICT,
        UnauthorizedException: status.HTTP_401_UNAUTHORIZED,
        ForbiddenException: status.HTTP_403_FORBIDDEN,
        RateLimitException: status.HTTP_429_TOO_MANY_REQUESTS,
        DatabaseException: status.HTTP_500_INTERNAL_SERVER_ERROR,
    }
    
    # Get appropriate status code
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    for exc_type, code in status_map.items():
        if isinstance(exc, exc_type):
            status_code = code
            break
    
    # Log based on severity
    if status_code >= 500:
        logger.error(
            f"Server error: {exc.message}",
            extra={
                'request_id': request_id,
                'error_code': exc.code,
                'error_details': exc.details,
                'path': request.url.path,
                'method': request.method
            },
            exc_info=True
        )
    else:
        logger.warning(
            f"Business error: {exc.message}",
            extra={
                'request_id': request_id,
                'error_code': exc.code,
                'error_details': exc.details,
                'status_code': status_code,
                'path': request.url.path
            }
        )
    
    # Build response
    response = ErrorResponse(
        success=False,
        message=exc.message,
        error_code=exc.code,
        error_details=exc.details,
        request_id=request_id
    )
    
    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(exclude_none=True, mode='json')
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    Handle Pydantic validation errors with detailed field information.
    """
    request_id = get_request_id(request)
    
    # Extract validation errors
    validation_errors = []
    for error in exc.errors():
        field = ".".join(str(loc) for loc in error["loc"][1:])  # Skip 'body' prefix
        validation_errors.append(
            ValidationErrorDetail(
                field=field,
                message=error["msg"],
                code=error["type"],
                value=error.get("input")
            )
        )
    
    logger.warning(
        f"Validation error: {len(validation_errors)} field(s) failed",
        extra={
            'request_id': request_id,
            'validation_errors': [e.model_dump() for e in validation_errors],
            'path': request.url.path,
            'method': request.method
        }
    )
    
    response = ErrorResponse(
        success=False,
        message="Validation failed",
        error_code="VALIDATION_ERROR",
        validation_errors=validation_errors,
        request_id=request_id
    )
    
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=response.model_dump(exclude_none=True, mode='json')
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """
    Handle HTTP exceptions with consistent format.
    """
    request_id = get_request_id(request)
    
    # Handle detail as dict or string
    if isinstance(exc.detail, dict):
        message = exc.detail.get("message", "Request failed")
        error_code = exc.detail.get("code", "HTTP_ERROR")
        error_details = {k: v for k, v in exc.detail.items() if k not in ["message", "code"]}
    else:
        message = str(exc.detail)
        error_code = f"HTTP_{exc.status_code}"
        error_details = None
    
    # Log based on status code
    if exc.status_code >= 500:
        logger.error(
            f"HTTP {exc.status_code}: {message}",
            extra={
                'request_id': request_id,
                'status_code': exc.status_code,
                'path': request.url.path,
                'method': request.method
            }
        )
    elif exc.status_code >= 400:
        logger.warning(
            f"HTTP {exc.status_code}: {message}",
            extra={
                'request_id': request_id,
                'status_code': exc.status_code,
                'path': request.url.path
            }
        )
    
    response = ErrorResponse(
        success=False,
        message=message,
        error_code=error_code,
        error_details=error_details,
        request_id=request_id
    )
    
    return JSONResponse(
        status_code=exc.status_code,
        content=response.model_dump(exclude_none=True, mode='json')
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Handle unexpected exceptions with minimal information exposure.
    """
    request_id = get_request_id(request)
    
    # Log full error details
    logger.error(
        f"Unexpected error: {type(exc).__name__}: {str(exc)}",
        extra={
            'request_id': request_id,
            'error_type': type(exc).__name__,
            'path': request.url.path,
            'method': request.method
        },
        exc_info=True
    )
    
    # Return generic error to client
    response = ErrorResponse(
        success=False,
        message="An unexpected error occurred. Please try again or contact support.",
        error_code="INTERNAL_ERROR",
        request_id=request_id
    )
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=response.model_dump(exclude_none=True, mode='json')
    )


def register_exception_handlers(app):
    """
    Register all exception handlers with the FastAPI app.
    
    Args:
        app: FastAPI application instance
    """
    # Business exceptions
    app.exception_handler(BusinessException)(business_exception_handler)
    
    # Validation exceptions
    app.exception_handler(RequestValidationError)(validation_exception_handler)
    
    # HTTP exceptions
    app.exception_handler(StarletteHTTPException)(http_exception_handler)
    
    # Generic exceptions (must be last)
    app.exception_handler(Exception)(generic_exception_handler)
    
    logger.info("Exception handlers registered")