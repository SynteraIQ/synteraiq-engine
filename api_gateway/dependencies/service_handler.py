"""
Simple Service Handler - Clean replacement for UnifiedHandler

Provides common service patterns without complex async dependency injection issues.
Follows FastAPI best practices with explicit, predictable behavior.
"""

from typing import Any, Dict, Type, Optional, List
from uuid import uuid4
import logging
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser
from core_platform.utils.logging import get_logger
from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    DatabaseException,
    BusinessException,
)

logger = get_logger(__name__)


class ServiceHandler:
    """
    Simple service handler providing common patterns without complex abstractions.

    Key principles:
    - No async operations in constructor (fixes UnifiedHandler issue)
    - Explicit over implicit behavior
    - Single responsibility - just common service patterns
    - Easy to understand and debug
    """

    def __init__(self, session: AsyncSession, current_user: CurrentUser, request_id: Optional[str] = None):
        """
        Initialize handler with session and user context.

        Args:
            session: Database session
            current_user: Authenticated user context
            request_id: Optional request ID for logging
        """
        self.session = session
        self.current_user = current_user
        self.request_id = request_id or str(uuid4())

        # Context for logging
        self.context = {
            "request_id": self.request_id,
            "user_id": str(current_user.id) if current_user.id else None,
            "account_id": str(current_user.account_id) if current_user.account_id else None,
            "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None
        }

    async def execute_service(self, service_class: Type, method_name: str, **kwargs) -> Any:
        """
        Execute a service method with error handling and logging.

        Args:
            service_class: Service class to instantiate
            method_name: Method name to call
            **kwargs: Arguments to pass to the method

        Returns:
            Result from service method

        Raises:
            HTTPException: On service errors
        """
        try:
            # Instantiate service with session
            service = service_class(self.session)

            # Get method
            if not hasattr(service, method_name):
                logger.error(f"Method {method_name} not found on {service_class.__name__}")
                raise HTTPException(
                    status_code=500,
                    detail={"message": "Service method not found", "code": "METHOD_NOT_FOUND"}
                )

            method = getattr(service, method_name)

            # Log execution
            logger.info(
                f"Executing {service_class.__name__}.{method_name}",
                extra={**self.context, "service": service_class.__name__, "method": method_name}
            )

            # Execute method
            result = await method(**kwargs)

            logger.debug(f"Service execution completed successfully")
            return result

        except DuplicateResourceException:
            # Bubble business duplicate errors for router-level handling (e.g., 409)
            raise
        except ValidationException:
            # Bubble validation errors for router-level 422 mapping
            raise
        except DatabaseException:
            # Bubble database-layer wrapped business errors
            raise
        except BusinessException as e:
            # Convert BusinessException to 400 Bad Request
            logger.warning(
                f"Business error: {e.message}",
                extra={**self.context, "error_code": e.code, "error": str(e)}
            )
            raise HTTPException(
                status_code=400,
                detail={
                    "message": e.message,
                    "code": e.code,
                    "details": e.details,
                    "timestamp": datetime.now().isoformat()
                }
            )
        except HTTPException:
            # Re-raise HTTP exceptions as-is
            raise
        except Exception as e:
            logger.error(
                f"Service execution failed: {e}",
                extra={**self.context, "error": str(e)},
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail={"message": "Service execution failed", "code": "SERVICE_ERROR"}
            )

    def success_response(
        self,
        data: Any,
        message: str = "Success",
        meta: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Create standardized success response.

        Args:
            data: Response data
            message: Success message
            meta: Optional metadata

        Returns:
            Standardized success response
        """
        response = {
            "success": True,
            "data": data,
            "message": message,
            "timestamp": datetime.now().isoformat()
        }

        if meta:
            response["meta"] = meta

        return response

    def error_response(
        self,
        message: str,
        code: str = "ERROR",
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Raise standardized error response.

        Args:
            message: Error message
            code: Error code
            status_code: HTTP status code
            details: Optional error details

        Raises:
            HTTPException: With standardized error format
        """
        error_detail = {
            "message": message,
            "code": code,
            "timestamp": datetime.now().isoformat()
        }

        if details:
            error_detail["details"] = details

        logger.warning(f"Error response: {message}", extra={**self.context, "code": code})

        raise HTTPException(status_code=status_code, detail=error_detail)

    def not_found(self, resource: str, resource_id: Any = None) -> None:
        """
        Raise standardized not found error.

        Args:
            resource: Resource type name
            resource_id: Optional resource identifier
        """
        message = f"{resource} not found"
        if resource_id:
            message += f" (ID: {resource_id})"

        self.error_response(message, "NOT_FOUND", 404)

    def validation_error(self, message: str, errors: List[str] = None) -> None:
        """
        Raise standardized validation error.

        Args:
            message: Validation error message
            errors: List of specific validation errors
        """
        details = {"errors": errors} if errors else None
        self.error_response(message, "VALIDATION_ERROR", 422, details)

    async def paginated_response(
        self,
        service_class: Type,
        method_name: str,
        page: int = 1,
        page_size: int = 20,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Execute service method with pagination and return standardized response.

        Args:
            service_class: Service class
            method_name: Method name
            page: Page number (1-based)
            page_size: Items per page
            **kwargs: Additional method arguments

        Returns:
            Paginated response with items and metadata
        """
        # Calculate offset
        offset = (page - 1) * page_size

        # Add pagination to kwargs
        kwargs.update({
            "limit": page_size,
            "offset": offset
        })

        # Execute service method
        result = await self.execute_service(service_class, method_name, **kwargs)

        # Handle different result formats
        if isinstance(result, dict):
            items = result.get("items", result.get("data", []))
            total = result.get("total", len(items))
        else:
            # Assume result is list of items
            items = result if isinstance(result, list) else []
            total = len(items)

        # Calculate pagination metadata
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        has_next = page < total_pages
        has_prev = page > 1

        return self.success_response(
            data=items,
            message=f"Found {len(items)} items",
            meta={
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": total_pages,
                    "has_next": has_next,
                    "has_prev": has_prev
                }
            }
        )


# Convenience functions for dependency injection
def get_service_handler(
    session: AsyncSession,
    current_user: CurrentUser,
    request_id: Optional[str] = None
) -> ServiceHandler:
    """Create ServiceHandler instance with dependencies."""
    return ServiceHandler(session, current_user, request_id)
