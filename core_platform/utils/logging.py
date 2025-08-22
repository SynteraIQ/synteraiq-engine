"""
Production-ready logging utilities for debugging and monitoring.

Provides structured logging with request context, timing, and tracing.
"""

import logging
import time
import traceback
from contextvars import ContextVar
from functools import wraps
from typing import Any, Callable, Dict, Optional
from uuid import UUID, uuid4

# Context variables for request-scoped data
request_id_context: ContextVar[Optional[str]] = ContextVar('request_id', default=None)
user_id_context: ContextVar[Optional[UUID]] = ContextVar('user_id', default=None)
account_id_context: ContextVar[Optional[UUID]] = ContextVar('account_id', default=None)


class StructuredLogger:
    """Enhanced logger with structured logging and context."""
    
    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
        self._setup_formatter()
    
    def _setup_formatter(self):
        """Set up structured log formatting."""
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - [%(request_id)s] - %(message)s'
        )
        for handler in self.logger.handlers:
            handler.setFormatter(formatter)
    
    def _add_context(self, extra: Dict[str, Any]) -> Dict[str, Any]:
        """Add request context to log extra data."""
        extra = extra or {}
        extra['request_id'] = request_id_context.get() or 'no-request-id'
        
        if user_id := user_id_context.get():
            extra['user_id'] = str(user_id)
        
        if account_id := account_id_context.get():
            extra['account_id'] = str(account_id)
        
        return extra
    
    def debug(self, msg: str, **kwargs):
        """Debug level logging with context."""
        extra = self._add_context(kwargs.pop('extra', {}))
        self.logger.debug(msg, extra=extra, **kwargs)
    
    def info(self, msg: str, **kwargs):
        """Info level logging with context."""
        extra = self._add_context(kwargs.pop('extra', {}))
        self.logger.info(msg, extra=extra, **kwargs)
    
    def warning(self, msg: str, **kwargs):
        """Warning level logging with context."""
        extra = self._add_context(kwargs.pop('extra', {}))
        self.logger.warning(msg, extra=extra, **kwargs)
    
    def error(self, msg: str, exc_info: bool = True, **kwargs):
        """Error level logging with context and traceback."""
        extra = self._add_context(kwargs.pop('extra', {}))
        
        # Add traceback if exception info requested
        if exc_info and 'traceback' not in extra:
            extra['traceback'] = traceback.format_exc()
        
        self.logger.error(msg, exc_info=exc_info, extra=extra, **kwargs)
    
    def critical(self, msg: str, exc_info: bool = True, **kwargs):
        """Critical level logging with context."""
        extra = self._add_context(kwargs.pop('extra', {}))
        
        if exc_info and 'traceback' not in extra:
            extra['traceback'] = traceback.format_exc()
        
        self.logger.critical(msg, exc_info=exc_info, extra=extra, **kwargs)


def get_logger(name: str) -> StructuredLogger:
    """Get a structured logger instance."""
    return StructuredLogger(name)


def log_timing(operation: str):
    """Decorator to log operation timing."""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            logger.debug(f"Starting {operation}")
            try:
                result = await func(*args, **kwargs)
                duration = time.time() - start_time
                logger.info(
                    f"Completed {operation}",
                    extra={'duration_ms': int(duration * 1000)}
                )
                return result
            except Exception as e:
                duration = time.time() - start_time
                logger.error(
                    f"Failed {operation} after {duration:.2f}s: {str(e)}",
                    extra={'duration_ms': int(duration * 1000)}
                )
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            logger.debug(f"Starting {operation}")
            try:
                result = func(*args, **kwargs)
                duration = time.time() - start_time
                logger.info(
                    f"Completed {operation}",
                    extra={'duration_ms': int(duration * 1000)}
                )
                return result
            except Exception as e:
                duration = time.time() - start_time
                logger.error(
                    f"Failed {operation} after {duration:.2f}s: {str(e)}",
                    extra={'duration_ms': int(duration * 1000)}
                )
                raise
        
        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


def set_request_context(
    request_id: Optional[str] = None,
    user_id: Optional[UUID] = None,
    account_id: Optional[UUID] = None
):
    """Set request context for logging."""
    if request_id:
        request_id_context.set(request_id)
    if user_id:
        user_id_context.set(user_id)
    if account_id:
        account_id_context.set(account_id)


def generate_request_id() -> str:
    """Generate a unique request ID."""
    return str(uuid4())


class LogContext:
    """Context manager for temporary logging context."""
    
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.tokens = {}
    
    def __enter__(self):
        """Set context variables."""
        if 'request_id' in self.kwargs:
            self.tokens['request_id'] = request_id_context.set(self.kwargs['request_id'])
        if 'user_id' in self.kwargs:
            self.tokens['user_id'] = user_id_context.set(self.kwargs['user_id'])
        if 'account_id' in self.kwargs:
            self.tokens['account_id'] = account_id_context.set(self.kwargs['account_id'])
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Reset context variables."""
        for key, token in self.tokens.items():
            if key == 'request_id':
                request_id_context.reset(token)
            elif key == 'user_id':
                user_id_context.reset(token)
            elif key == 'account_id':
                account_id_context.reset(token)