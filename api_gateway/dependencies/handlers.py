"""
Unified Handler Pattern for Clean Routers

This module provides a single handler that combines:
- Exception handling
- ServiceResult transformation
- Transaction management (optional)
- Logging

Usage:
    @router.post("/endpoint")
    async def endpoint(
        handler: RouteHandler = Depends()
    ):
        return await handler.execute(
            service.operation,
            param1=value1
        )
"""

from typing import Any, Callable, Optional, Dict
from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from api_gateway.dependencies.exceptions import ExceptionHandler, get_exception_handler
from api_gateway.dependencies.responses import ResponseTransformer
from api_gateway.dependencies.common import get_request_id
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class RouteHandler:
    """
    Unified handler for route operations.
    
    Combines:
    - Exception handling with user-friendly messages
    - ServiceResult transformation
    - Request context (user, request_id)
    - Logging
    
    Usage:
        @router.post("/proposals")
        async def create_proposal(
            request_data: Dict[str, Any] = Body(...),
            handler: RouteHandler = Depends()
        ):
            # Validate input using Pydantic contract
            try:
                contract = CreateProposalRequest(**request_data)
                validated_data = contract.model_dump(exclude_unset=False, exclude_none=False)
            except Exception as e:
                return handler.validation_error(f"Validation error: {str(e)}")

            # Execute with automatic error handling
            return await handler.execute(
                operation_name="create_proposal",
                service_method=handler.get_service(ProposalService).create_proposal,
                **validated_data
            )
    """
    
    def __init__(
        self,
        current_user: CurrentUser = Depends(get_current_user),
        session: AsyncSession = Depends(get_async_session),
        request_id: str = Depends(get_request_id),
        exception_handler: ExceptionHandler = Depends(get_exception_handler)
    ):
        self.current_user = current_user
        self.session = session
        self.request_id = request_id
        self.exception_handler = exception_handler
        self.logger = logger
        
        # Common context for all operations
        self.context = {
            "user_id": str(current_user.id),
            "user_email": current_user.email,
            "account_id": str(current_user.account_id),
            "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
            "request_id": request_id
        }
    
    def get_service(self, service_class: type) -> Any:
        """
        Get a service instance with the current session.
        
        Args:
            service_class: The service class to instantiate
            
        Returns:
            Service instance
        """
        return service_class(self.session)
    
    async def execute(
        self,
        service_method: Callable,
        operation_name: Optional[str] = None,
        extract_data: bool = True,
        **kwargs
    ) -> Any:
        """
        Execute a service method with full error handling and result transformation.
        
        Args:
            service_method: The service method to execute
            operation_name: Name for logging (defaults to method name)
            extract_data: If True, extract data from ServiceResult
            **kwargs: Arguments to pass to the service method
            
        Returns:
            Transformed response data
            
        Raises:
            HTTPException with appropriate status and error details
        """
        op_name = operation_name or service_method.__name__
        
        # Log operation start
        self.logger.info(
            f"🚀 {op_name} started",
            extra={
                **self.context,
                "operation": op_name,
                "params": {k: v for k, v in kwargs.items() if k not in ['password', 'token']}
            }
        )
        
        try:
            # Execute with exception handling
            result = await self.exception_handler.handle(
                op_name,
                service_method,
                **kwargs
            )
            
            # Handle ServiceResult
            if isinstance(result, ServiceResult):
                if result.success:
                    self.logger.info(
                        f"✅ {op_name} succeeded: {result.message}",
                        extra={
                            **self.context,
                            "operation": op_name,
                            "success": True
                        }
                    )
                    
                    if extract_data:
                        return result.data if result.data is not None else {}
                    else:
                        return {
                            "success": True,
                            "message": result.message,
                            "data": result.data,
                            "metadata": result.metadata
                        }
                else:
                    # ServiceResult indicates failure
                    self.logger.warning(
                        f"❌ {op_name} failed: {result.message}",
                        extra={
                            **self.context,
                            "operation": op_name,
                            "success": False,
                            "errors": result.errors
                        }
                    )
                    
                    # Determine appropriate status code
                    status_code = status.HTTP_400_BAD_REQUEST
                    if result.status == ServiceResultStatus.NOT_FOUND:
                        status_code = status.HTTP_404_NOT_FOUND
                    elif result.status == ServiceResultStatus.UNAUTHORIZED:
                        status_code = status.HTTP_403_FORBIDDEN
                    elif result.status == ServiceResultStatus.VALIDATION_ERROR:
                        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
                    
                    raise HTTPException(
                        status_code=status_code,
                        detail={
                            "message": result.message,
                            "code": result.status.value.upper(),
                            "errors": result.errors,
                            "request_id": self.request_id
                        }
                    )
            else:
                # Not a ServiceResult, return as-is
                self.logger.info(
                    f"✅ {op_name} completed",
                    extra={
                        **self.context,
                        "operation": op_name,
                        "success": True
                    }
                )
                return result
                
        except HTTPException:
            # Already handled, just re-raise
            raise
        except Exception as e:
            # Unexpected error
            self.logger.error(
                f"💥 {op_name} unexpected error: {str(e)}",
                extra={
                    **self.context,
                    "operation": op_name,
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            raise
    
    def validation_error(
        self,
        message: str,
        field: Optional[str] = None,
        code: str = "VALIDATION_ERROR"
    ) -> None:
        """
        Raise a validation error with consistent formatting.
        
        Args:
            message: Error message
            field: Optional field that failed validation
            code: Error code
            
        Raises:
            HTTPException with 422 status
        """
        self.logger.warning(
            f"Validation failed: {message}",
            extra={
                **self.context,
                "error": message,
                "field": field
            }
        )
        
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": message,
                "code": code,
                "field": field,
                "request_id": self.request_id
            }
        )
    
    def not_found(
        self,
        resource: str,
        identifier: Optional[str] = None
    ) -> None:
        """
        Raise a not found error.
        
        Args:
            resource: Type of resource not found
            identifier: Optional identifier
            
        Raises:
            HTTPException with 404 status
        """
        message = f"{resource} not found"
        if identifier:
            message = f"{resource} '{identifier}' not found"
        
        self.logger.warning(
            message,
            extra={
                **self.context,
                "resource": resource,
                "identifier": identifier
            }
        )
        
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": message,
                "code": "NOT_FOUND",
                "resource": resource,
                "request_id": self.request_id
            }
        )
    
    def forbidden(
        self,
        action: str,
        resource: Optional[str] = None
    ) -> None:
        """
        Raise a forbidden error.
        
        Args:
            action: Action that was forbidden
            resource: Optional resource
            
        Raises:
            HTTPException with 403 status
        """
        message = f"You don't have permission to {action}"
        if resource:
            message = f"You don't have permission to {action} {resource}"
        
        self.logger.warning(
            f"Forbidden: {message}",
            extra={
                **self.context,
                "action": action,
                "resource": resource
            }
        )
        
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": message,
                "code": "FORBIDDEN",
                "action": action,
                "request_id": self.request_id
            }
        )
    
    def success(
        self,
        data: Any = None,
        message: str = "Operation successful",
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Return a successful response.
        
        Args:
            data: Response data
            message: Success message
            metadata: Optional metadata
            
        Returns:
            Formatted success response
        """
        return {
            "success": True,
            "message": message,
            "data": data,
            "metadata": metadata or {},
            "request_id": self.request_id
        }


def get_route_handler() -> RouteHandler:
    """Dependency to get route handler."""
    return RouteHandler()