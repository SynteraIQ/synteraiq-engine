"""
Base IQ Service

Foundation class for all IQ services providing common functionality
and standardized patterns.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
from abc import ABC, abstractmethod

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.utils.logging import get_logger
from .iq_service_protocols import IQServiceProtocol, IQResult, IQContext, IQStatus

logger = get_logger(__name__)


class BaseIQService(BaseService, ABC):
    """
    Base class for all IQ services.
    
    Provides common functionality for:
    - Input validation
    - Error handling
    - Performance monitoring
    - Context management
    - Result standardization
    """
    
    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        super().__init__(session, current_user_id, request_id, session_id)
        self._service_name = self.__class__.__name__
        self._start_time: Optional[datetime] = None
    
    @abstractmethod
    async def process(
        self, 
        input_data: Any, 
        context: IQContext
    ) -> IQResult[Any]:
        """
        Process input data and return result.
        
        Must be implemented by subclasses.
        """
        pass
    
    async def validate_input(self, input_data: Any) -> bool:
        """
        Validate input data.
        
        Override in subclasses for specific validation logic.
        """
        return input_data is not None
    
    def get_service_info(self) -> Dict[str, Any]:
        """
        Get service information.
        
        Returns:
            Dictionary with service metadata
        """
        return {
            "service_name": self._service_name,
            "service_type": "IQ_SERVICE",
            "version": "1.0.0",
            "capabilities": self._get_capabilities(),
            "dependencies": self._get_dependencies()
        }
    
    def _get_capabilities(self) -> List[str]:
        """
        Get list of service capabilities.
        
        Override in subclasses to specify capabilities.
        """
        return []
    
    def _get_dependencies(self) -> List[str]:
        """
        Get list of service dependencies.
        
        Override in subclasses to specify dependencies.
        """
        return []
    
    async def _execute_with_monitoring(
        self, 
        input_data: Any, 
        context: IQContext
    ) -> IQResult[Any]:
        """
        Execute processing with monitoring and error handling.
        
        Args:
            input_data: Input data for processing
            context: IQ operation context
            
        Returns:
            IQResult with processed data or error information
        """
        self._start_time = datetime.utcnow()
        
        try:
            # Validate input
            if not await self.validate_input(input_data):
                return IQResult.error_result(
                    "Invalid input data",
                    error_code="INVALID_INPUT"
                )
            
            # Log operation start
            logger.info(
                f"Starting {self._service_name} operation",
                extra={
                    "request_id": context.request_id,
                    "user_id": str(context.user_id) if context.user_id else None,
                    "workspace_id": str(context.workspace_id) if context.workspace_id else None
                }
            )
            
            # Execute processing
            result = await self.process(input_data, context)
            
            # Calculate processing time
            processing_time_ms = self._calculate_processing_time()
            if result.processing_time_ms is None:
                result.processing_time_ms = processing_time_ms
            
            # Log completion
            logger.info(
                f"Completed {self._service_name} operation",
                extra={
                    "request_id": context.request_id,
                    "success": result.success,
                    "processing_time_ms": processing_time_ms
                }
            )
            
            return result
            
        except Exception as e:
            processing_time_ms = self._calculate_processing_time()
            logger.error(
                f"Error in {self._service_name} operation: {e}",
                extra={
                    "request_id": context.request_id,
                    "error": str(e),
                    "processing_time_ms": processing_time_ms
                }
            )
            
            return IQResult.error_result(
                f"Error in {self._service_name}: {str(e)}",
                error_code="PROCESSING_ERROR",
                metadata={"processing_time_ms": processing_time_ms}
            )
    
    def _calculate_processing_time(self) -> int:
        """Calculate processing time in milliseconds."""
        if self._start_time is None:
            return 0
        
        delta = datetime.utcnow() - self._start_time
        return int(delta.total_seconds() * 1000)
    
    def _create_context(
        self, 
        user_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> IQContext:
        """
        Create IQ context with default values.
        
        Args:
            user_id: User ID (defaults to current user)
            workspace_id: Workspace ID
            account_id: Account ID (account-scoped knowledge when workspace is None)
            request_id: Request ID (defaults to current request)
            session_id: Session ID (defaults to current session)
            metadata: Additional metadata
            
        Returns:
            IQContext instance
        """
        return IQContext(
            user_id=user_id or self.current_user_id,
            workspace_id=workspace_id,
            account_id=account_id,
            request_id=request_id or self.request_id,
            session_id=session_id or self.session_id,
            metadata=metadata
        )
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check for the service.
        
        Returns:
            Dictionary with health status information
        """
        return {
            "service": self._service_name,
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "capabilities": self._get_capabilities(),
            "dependencies": self._get_dependencies()
        }
