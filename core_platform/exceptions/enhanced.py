"""
Enhanced error handling with retry patterns and detailed error context.
"""

import asyncio
import time
from typing import Any, Callable, Dict, List, Optional, Type, Union
from functools import wraps
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4

from core_platform.exceptions.business import BusinessException
from core_platform.utils.logging import get_logger, LogEvent, LogLevel


@dataclass
class ErrorContext:
    """Comprehensive error context for debugging and monitoring."""
    error_id: str = field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    operation: Optional[str] = None
    user_id: Optional[UUID] = None
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    request_id: Optional[str] = None
    
    # Error details
    exception_type: Optional[str] = None
    exception_message: Optional[str] = None
    stack_trace: Optional[str] = None
    
    # Context data
    input_data: Optional[Dict[str, Any]] = None
    system_state: Optional[Dict[str, Any]] = None
    performance_metrics: Optional[Dict[str, Any]] = None
    
    # Recovery attempts
    retry_count: int = 0
    recovery_attempts: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging."""
        return {
            'error_id': self.error_id,
            'timestamp': self.timestamp.isoformat(),
            'operation': self.operation,
            'user_id': str(self.user_id) if self.user_id else None,
            'account_id': str(self.account_id) if self.account_id else None,
            'workspace_id': str(self.workspace_id) if self.workspace_id else None,
            'request_id': self.request_id,
            'exception_type': self.exception_type,
            'exception_message': self.exception_message,
            'retry_count': self.retry_count,
            'recovery_attempts': self.recovery_attempts,
            'input_data': self.input_data,
            'system_state': self.system_state,
            'performance_metrics': self.performance_metrics
        }


class EnhancedException(BusinessException):
    """Enhanced exception with detailed context and recovery information."""
    
    def __init__(
        self,
        message: str,
        code: str = "ENHANCED_ERROR",
        context: Optional[ErrorContext] = None,
        original_exception: Optional[Exception] = None,
        recovery_suggestions: Optional[List[str]] = None,
        **kwargs
    ):
        super().__init__(message, code, kwargs)
        self.context = context or ErrorContext()
        self.original_exception = original_exception
        self.recovery_suggestions = recovery_suggestions or []
        
        # Update context with exception details
        if original_exception:
            self.context.exception_type = type(original_exception).__name__
            self.context.exception_message = str(original_exception)


class RetryableException(EnhancedException):
    """Exception that indicates operation should be retried."""
    
    def __init__(
        self,
        message: str,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        **kwargs
    ):
        super().__init__(message, code="RETRYABLE_ERROR", **kwargs)
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds


class CriticalSystemException(EnhancedException):
    """Critical system error that requires immediate attention."""
    
    def __init__(
        self,
        message: str,
        system_component: str,
        impact_level: str = "HIGH",
        **kwargs
    ):
        super().__init__(message, code="CRITICAL_SYSTEM_ERROR", **kwargs)
        self.system_component = system_component
        self.impact_level = impact_level


class DataIntegrityException(EnhancedException):
    """Data integrity violation with detailed field information."""
    
    def __init__(
        self,
        message: str,
        entity_type: str,
        entity_id: Optional[UUID] = None,
        constraint_violated: Optional[str] = None,
        field_values: Optional[Dict[str, Any]] = None,
        **kwargs
    ):
        super().__init__(message, code="DATA_INTEGRITY_ERROR", **kwargs)
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.constraint_violated = constraint_violated
        self.field_values = field_values or {}


class PerformanceException(EnhancedException):
    """Performance threshold exceeded exception."""
    
    def __init__(
        self,
        message: str,
        operation: str,
        duration_ms: int,
        threshold_ms: int,
        **kwargs
    ):
        super().__init__(message, code="PERFORMANCE_ERROR", **kwargs)
        self.operation = operation
        self.duration_ms = duration_ms
        self.threshold_ms = threshold_ms


def with_error_context(
    operation: str,
    capture_input: bool = True,
    capture_performance: bool = True,
    log_level: LogLevel = LogLevel.ERROR
):
    """
    Decorator to add comprehensive error context to operations.
    
    Args:
        operation: Operation name for context
        capture_input: Whether to capture input parameters
        capture_performance: Whether to capture performance metrics
        log_level: Log level for errors
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            context = ErrorContext(operation=operation)
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            # Capture input data if requested
            if capture_input:
                try:
                    context.input_data = {
                        'args': [str(arg) for arg in args],
                        'kwargs': {k: str(v) for k, v in kwargs.items()}
                    }
                except Exception:
                    context.input_data = {'capture_error': 'Failed to capture input data'}
            
            try:
                result = await func(*args, **kwargs)
                
                # Capture performance metrics
                if capture_performance:
                    duration_ms = int((time.time() - start_time) * 1000)
                    context.performance_metrics = {
                        'duration_ms': duration_ms,
                        'success': True
                    }
                
                return result
                
            except Exception as e:
                duration_ms = int((time.time() - start_time) * 1000)
                
                # Update context with error details
                context.exception_type = type(e).__name__
                context.exception_message = str(e)
                
                if capture_performance:
                    context.performance_metrics = {
                        'duration_ms': duration_ms,
                        'success': False
                    }
                
                # Log with full context
                logger.error(
                    f"Operation {operation} failed: {str(e)}",
                    event=LogEvent.DATABASE_ERROR if 'database' in str(e).lower() else None,
                    extra=context.to_dict(),
                    exc_info=True
                )
                
                # Wrap exception with context if not already enhanced
                if not isinstance(e, EnhancedException):
                    raise EnhancedException(
                        message=f"Operation {operation} failed: {str(e)}",
                        context=context,
                        original_exception=e
                    )
                
                # Update existing context
                if isinstance(e, EnhancedException):
                    e.context.performance_metrics = context.performance_metrics
                
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            context = ErrorContext(operation=operation)
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            # Capture input data if requested
            if capture_input:
                try:
                    context.input_data = {
                        'args': [str(arg) for arg in args],
                        'kwargs': {k: str(v) for k, v in kwargs.items()}
                    }
                except Exception:
                    context.input_data = {'capture_error': 'Failed to capture input data'}
            
            try:
                result = func(*args, **kwargs)
                
                # Capture performance metrics
                if capture_performance:
                    duration_ms = int((time.time() - start_time) * 1000)
                    context.performance_metrics = {
                        'duration_ms': duration_ms,
                        'success': True
                    }
                
                return result
                
            except Exception as e:
                duration_ms = int((time.time() - start_time) * 1000)
                
                # Update context with error details
                context.exception_type = type(e).__name__
                context.exception_message = str(e)
                
                if capture_performance:
                    context.performance_metrics = {
                        'duration_ms': duration_ms,
                        'success': False
                    }
                
                # Log with full context
                logger.error(
                    f"Operation {operation} failed: {str(e)}",
                    extra=context.to_dict(),
                    exc_info=True
                )
                
                # Wrap exception with context if not already enhanced
                if not isinstance(e, EnhancedException):
                    raise EnhancedException(
                        message=f"Operation {operation} failed: {str(e)}",
                        context=context,
                        original_exception=e
                    )
                
                raise
        
        # Return appropriate wrapper
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


def with_retry(
    max_retries: int = 3,
    backoff_seconds: float = 1.0,
    exponential_backoff: bool = True,
    retry_on: Union[Type[Exception], tuple] = Exception,
    operation_name: Optional[str] = None
):
    """
    Decorator to add retry logic with exponential backoff.
    
    Args:
        max_retries: Maximum number of retry attempts
        backoff_seconds: Base backoff time in seconds
        exponential_backoff: Whether to use exponential backoff
        retry_on: Exception types to retry on
        operation_name: Operation name for logging
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            op_name = operation_name or func.__name__
            
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                
                except retry_on as e:
                    if attempt == max_retries:
                        logger.error(
                            f"Operation {op_name} failed after {max_retries} retries",
                            extra={
                                'operation': op_name,
                                'total_attempts': attempt + 1,
                                'final_error': str(e)
                            }
                        )
                        raise RetryableException(
                            message=f"Operation {op_name} failed after {max_retries} retries: {str(e)}",
                            max_retries=max_retries,
                            backoff_seconds=backoff_seconds,
                            original_exception=e
                        )
                    
                    # Calculate backoff time
                    if exponential_backoff:
                        wait_time = backoff_seconds * (2 ** attempt)
                    else:
                        wait_time = backoff_seconds
                    
                    logger.warning(
                        f"Operation {op_name} failed (attempt {attempt + 1}/{max_retries + 1}), "
                        f"retrying in {wait_time}s: {str(e)}",
                        extra={
                            'operation': op_name,
                            'attempt': attempt + 1,
                            'max_attempts': max_retries + 1,
                            'backoff_seconds': wait_time,
                            'error': str(e)
                        }
                    )
                    
                    await asyncio.sleep(wait_time)
                
                except Exception as e:
                    # Non-retryable exception
                    logger.error(
                        f"Operation {op_name} failed with non-retryable error: {str(e)}",
                        extra={
                            'operation': op_name,
                            'attempt': attempt + 1,
                            'error_type': type(e).__name__
                        }
                    )
                    raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            op_name = operation_name or func.__name__
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                
                except retry_on as e:
                    if attempt == max_retries:
                        logger.error(
                            f"Operation {op_name} failed after {max_retries} retries",
                            extra={
                                'operation': op_name,
                                'total_attempts': attempt + 1,
                                'final_error': str(e)
                            }
                        )
                        raise RetryableException(
                            message=f"Operation {op_name} failed after {max_retries} retries: {str(e)}",
                            max_retries=max_retries,
                            backoff_seconds=backoff_seconds,
                            original_exception=e
                        )
                    
                    # Calculate backoff time
                    if exponential_backoff:
                        wait_time = backoff_seconds * (2 ** attempt)
                    else:
                        wait_time = backoff_seconds
                    
                    logger.warning(
                        f"Operation {op_name} failed (attempt {attempt + 1}/{max_retries + 1}), "
                        f"retrying in {wait_time}s: {str(e)}",
                        extra={
                            'operation': op_name,
                            'attempt': attempt + 1,
                            'max_attempts': max_retries + 1,
                            'backoff_seconds': wait_time,
                            'error': str(e)
                        }
                    )
                    
                    time.sleep(wait_time)
                
                except Exception as e:
                    # Non-retryable exception
                    logger.error(
                        f"Operation {op_name} failed with non-retryable error: {str(e)}",
                        extra={
                            'operation': op_name,
                            'attempt': attempt + 1,
                            'error_type': type(e).__name__
                        }
                    )
                    raise
        
        # Return appropriate wrapper
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


class ErrorRecoveryManager:
    """Manages error recovery strategies and fallback mechanisms."""
    
    def __init__(self):
        self.recovery_strategies: Dict[str, Callable] = {}
        self.fallback_strategies: Dict[str, Callable] = {}
        self.logger = get_logger(__name__)
    
    def register_recovery(self, error_type: str, recovery_func: Callable):
        """Register a recovery strategy for a specific error type."""
        self.recovery_strategies[error_type] = recovery_func
        self.logger.info(f"Registered recovery strategy for {error_type}")
    
    def register_fallback(self, operation: str, fallback_func: Callable):
        """Register a fallback strategy for a specific operation."""
        self.fallback_strategies[operation] = fallback_func
        self.logger.info(f"Registered fallback strategy for {operation}")
    
    async def attempt_recovery(
        self,
        exception: Exception,
        context: ErrorContext
    ) -> Optional[Any]:
        """Attempt to recover from an error using registered strategies."""
        error_type = type(exception).__name__
        
        if error_type in self.recovery_strategies:
            try:
                self.logger.info(f"Attempting recovery for {error_type}")
                result = await self.recovery_strategies[error_type](exception, context)
                
                context.recovery_attempts.append(f"Recovery successful for {error_type}")
                self.logger.info(f"Recovery successful for {error_type}")
                
                return result
                
            except Exception as recovery_error:
                self.logger.error(
                    f"Recovery failed for {error_type}: {str(recovery_error)}",
                    exc_info=True
                )
                context.recovery_attempts.append(f"Recovery failed for {error_type}: {str(recovery_error)}")
        
        return None
    
    async def use_fallback(self, operation: str, *args, **kwargs) -> Optional[Any]:
        """Use fallback strategy for an operation."""
        if operation in self.fallback_strategies:
            try:
                self.logger.info(f"Using fallback strategy for {operation}")
                result = await self.fallback_strategies[operation](*args, **kwargs)
                
                self.logger.info(f"Fallback successful for {operation}")
                return result
                
            except Exception as fallback_error:
                self.logger.error(
                    f"Fallback failed for {operation}: {str(fallback_error)}",
                    exc_info=True
                )
        
        return None


# Global error recovery manager instance
error_recovery_manager = ErrorRecoveryManager()