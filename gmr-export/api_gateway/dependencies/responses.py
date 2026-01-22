"""
Response Transformer for Automatic ServiceResult Handling

This module provides a dependency that can be injected into routes
to automatically transform ServiceResult objects.
"""

from typing import TypeVar, Generic, Optional, Any, Dict
from fastapi import Depends, HTTPException, status
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
import logging

logger = logging.getLogger(__name__)

T = TypeVar('T')


class ResponseTransformer(Generic[T]):
    """
    A generic response transformer that handles ServiceResult objects.
    
    Usage as a dependency:
        @router.get("/items")
        async def get_items(
            service: ItemService = Depends(get_service),
            transform: ResponseTransformer = Depends()
        ):
            result = await service.get_items()
            return transform(result)
    """
    
    def __init__(
        self,
        success_status: int = status.HTTP_200_OK,
        extract_data: bool = True
    ):
        self.success_status = success_status
        self.extract_data = extract_data
    
    def __call__(self, result: ServiceResult) -> Any:
        """Transform a ServiceResult into appropriate response."""
        if not isinstance(result, ServiceResult):
            # If not a ServiceResult, return as-is
            return result
        
        if result.success:
            if self.extract_data:
                return result.data if result.data is not None else {}
            else:
                return {
                    "success": True,
                    "message": result.message,
                    "data": result.data
                }
        
        # Handle errors
        error_status = self._determine_error_status(result)
        
        raise HTTPException(
            status_code=error_status,
            detail={
                "message": result.message,
                "errors": result.errors,
                "warnings": result.warnings
            }
        )
    
    def _determine_error_status(self, result: ServiceResult) -> int:
        """Determine appropriate HTTP status for error."""
        if result.status == ServiceResultStatus.NOT_FOUND:
            return status.HTTP_404_NOT_FOUND
        elif result.status == ServiceResultStatus.VALIDATION_ERROR:
            return status.HTTP_422_UNPROCESSABLE_ENTITY
        elif result.status == ServiceResultStatus.PERMISSION_ERROR:
            return status.HTTP_403_FORBIDDEN
        elif "not found" in result.message.lower():
            return status.HTTP_404_NOT_FOUND
        elif result.warnings and not result.errors:
            return status.HTTP_400_BAD_REQUEST
        else:
            return status.HTTP_500_INTERNAL_SERVER_ERROR


# Pre-configured transformers for common use cases

def transform_response(
    result: ServiceResult,
    success_status: int = status.HTTP_200_OK
) -> Any:
    """
    Simple function to transform ServiceResult.
    
    Usage:
        @router.get("/items")
        async def get_items(service: ItemService = Depends(get_service)):
            result = await service.get_items()
            return transform_response(result)
    """
    transformer = ResponseTransformer(success_status=success_status)
    return transformer(result)


def transform_create_response(result: ServiceResult) -> Any:
    """Transform ServiceResult from create operations (201 on success)."""
    transformer = ResponseTransformer(success_status=status.HTTP_201_CREATED)
    return transformer(result)


def transform_delete_response(result: ServiceResult) -> None:
    """Transform ServiceResult from delete operations (204 on success)."""
    if result.success:
        return None  # 204 No Content
    transformer = ResponseTransformer()
    return transformer(result)


# Dependency providers for injection

def get_transformer() -> ResponseTransformer:
    """Get default response transformer."""
    return ResponseTransformer()


def get_create_transformer() -> ResponseTransformer:
    """Get transformer for create operations."""
    return ResponseTransformer(success_status=status.HTTP_201_CREATED)


class AutoTransform:
    """
    Context manager for automatic ServiceResult transformation.
    
    Usage:
        @router.get("/items")
        async def get_items(service: ItemService = Depends(get_service)):
            with AutoTransform() as transform:
                result = await service.get_items()
                return transform(result)
    """
    
    def __init__(self, **kwargs) -> None:
        self.transformer = ResponseTransformer(**kwargs)
    
    def __enter__(self) -> Any:
        return self.transformer
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if exc_type is not None:
            logger.error(f"Error in AutoTransform context: {exc_val}")
        return False
    
    def __call__(self, result: ServiceResult) -> Any:
        return self.transformer(result)