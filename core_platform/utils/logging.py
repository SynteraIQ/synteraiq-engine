"""
Production-ready logging utilities for debugging and monitoring.

Provides structured logging with request context, timing, and tracing.
"""

import logging
import time
import traceback
import json
from contextvars import ContextVar
from functools import wraps
from typing import Any, Callable, Dict, Optional, Tuple, Union
from uuid import UUID, uuid4
from datetime import datetime, timezone
from enum import Enum

# Context variables for request-scoped data
request_id_context: ContextVar[Optional[str]] = ContextVar('request_id', default=None)
user_id_context: ContextVar[Optional[UUID]] = ContextVar('user_id', default=None)
account_id_context: ContextVar[Optional[UUID]] = ContextVar('account_id', default=None)
workspace_id_context: ContextVar[Optional[UUID]] = ContextVar('workspace_id', default=None)
operation_context: ContextVar[Optional[str]] = ContextVar('operation', default=None)


class LogLevel(str, Enum):
    """Standard log levels."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class LogEvent(str, Enum):
    """Standardized log event types for consistent monitoring."""
    # Authentication events
    USER_LOGIN = "USER_LOGIN"
    USER_LOGOUT = "USER_LOGOUT"
    AUTH_FAILED = "AUTH_FAILED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    
    # Business operations
    ACCOUNT_CREATED = "ACCOUNT_CREATED"
    PROPOSAL_CREATED = "PROPOSAL_CREATED"
    PROPOSAL_SUBMITTED = "PROPOSAL_SUBMITTED"
    PROPOSAL_APPROVED = "PROPOSAL_APPROVED"
    PROPOSAL_REJECTED = "PROPOSAL_REJECTED"
    WORKFLOW_STARTED = "WORKFLOW_STARTED"
    WORKFLOW_COMPLETED = "WORKFLOW_COMPLETED"
    WORKFLOW_FAILED = "WORKFLOW_FAILED"
    WORKFLOW_PAUSED = "WORKFLOW_PAUSED"
    WORKFLOW_RESUMED = "WORKFLOW_RESUMED"
    WORKFLOW_CANCELLED = "WORKFLOW_CANCELLED"
    WORKFLOW_APPROVAL_DECISION = "WORKFLOW_APPROVAL_DECISION"
    
    # System events
    SERVICE_STARTED = "SERVICE_STARTED"
    SERVICE_STOPPED = "SERVICE_STOPPED"
    DATABASE_ERROR = "DATABASE_ERROR"
    EXTERNAL_API_CALL = "EXTERNAL_API_CALL"
    PERFORMANCE_ALERT = "PERFORMANCE_ALERT"
    SYSTEM_RESET = "SYSTEM_RESET"
    
    # Security events
    ACCOUNT_DELETED = "ACCOUNT_DELETED"
    ACCOUNT_RESTORED = "ACCOUNT_RESTORED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    SUSPICIOUS_ACTIVITY = "SUSPICIOUS_ACTIVITY"
    DATA_BREACH_ATTEMPT = "DATA_BREACH_ATTEMPT"


class RequestIdFilter(logging.Filter):
    """Filter to add request_id to LogRecord if missing."""

    def filter(self, record):
        """Add request_id to record if not present."""
        if not hasattr(record, 'request_id'):
            record.request_id = request_id_context.get() or 'no-request-id'
        return True


def _normalize_structured_log_message(
    msg: str,
    args: tuple,
    event: Optional[str],
) -> Tuple[str, Optional[str]]:
    """
    Support both:
    - stdlib-style: logger.info("hello %s", name)  →  %-format msg with args
    - legacy StructuredLogger: logger.info("message", "event_name")  →  no %, second str is event
    """
    if not args:
        return msg, event
    if "%" in msg or "%(" in msg:
        try:
            return msg % args, event
        except (TypeError, ValueError):
            if len(args) == 1:
                try:
                    return msg % args[0], event
                except (TypeError, ValueError):
                    pass
            return f"{msg} | args={args!r}", event
    if len(args) == 1 and isinstance(args[0], str) and event is None:
        return msg, args[0]
    try:
        return msg % args, event
    except (TypeError, ValueError):
        return f"{msg} | args={args!r}", event


class StructuredLogger:
    """Enhanced logger with structured logging and context."""

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
        self._setup_formatter()

    def _setup_formatter(self):
        """Set up structured log formatting."""
        # Add filter to ensure request_id is always present
        request_filter = RequestIdFilter()

        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - [%(request_id)s] - %(message)s'
        )
        for handler in self.logger.handlers:
            handler.addFilter(request_filter)
            handler.setFormatter(formatter)
    
    def _add_context(self, extra: Dict[str, Any]) -> Dict[str, Any]:
        """Add request context to log extra data."""
        extra = extra or {}
        extra['request_id'] = request_id_context.get() or 'no-request-id'
        extra['timestamp'] = datetime.now(timezone.utc).isoformat()
        
        if user_id := user_id_context.get():
            extra['user_id'] = str(user_id)
        
        if account_id := account_id_context.get():
            extra['account_id'] = str(account_id)
        
        if workspace_id := workspace_id_context.get():
            extra['workspace_id'] = str(workspace_id)
        
        if operation := operation_context.get():
            extra['operation'] = operation
        
        return extra
    
    def debug(self, msg: str, *args, event: Optional[str] = None, **kwargs):
        """Debug level logging with context. Supports %-format args like stdlib logging."""
        extra = self._add_context(kwargs.pop('extra', {}))
        msg, event = _normalize_structured_log_message(msg, args, event)
        if event:
            extra['event'] = event
        self.logger.debug(msg, extra=extra, **kwargs)
    
    def info(self, msg: str, *args, event: Optional[str] = None, **kwargs):
        """Info level logging with context. Supports %-format args like stdlib logging."""
        extra = self._add_context(kwargs.pop('extra', {}))
        msg, event = _normalize_structured_log_message(msg, args, event)
        if event:
            extra['event'] = event
        self.logger.info(msg, extra=extra, **kwargs)
    
    def warning(self, msg: str, *args, event: Optional[str] = None, **kwargs):
        """Warning level logging with context. Supports %-format args like stdlib logging."""
        extra = self._add_context(kwargs.pop('extra', {}))
        msg, event = _normalize_structured_log_message(msg, args, event)
        if event:
            extra['event'] = event
        self.logger.warning(msg, extra=extra, **kwargs)
    
    def error(self, msg: str, *args, event: Optional[str] = None, exc_info: bool = True, **kwargs):
        """Error level logging with context and traceback. Supports %-format args like stdlib logging."""
        extra = self._add_context(kwargs.pop('extra', {}))
        msg, event = _normalize_structured_log_message(msg, args, event)
        if event:
            extra['event'] = event
        
        # Add traceback if exception info requested
        if exc_info and 'traceback' not in extra:
            extra['traceback'] = traceback.format_exc()
        
        self.logger.error(msg, exc_info=exc_info, extra=extra, **kwargs)
    
    def critical(self, msg: str, *args, event: Optional[str] = None, exc_info: bool = True, **kwargs):
        """Critical level logging with context. Supports %-format args like stdlib logging."""
        extra = self._add_context(kwargs.pop('extra', {}))
        msg, event = _normalize_structured_log_message(msg, args, event)
        if event:
            extra['event'] = event
        
        if exc_info and 'traceback' not in extra:
            extra['traceback'] = traceback.format_exc()
        
        self.logger.critical(msg, exc_info=exc_info, extra=extra, **kwargs)
    
    def security_event(
        self,
        event: Union[LogEvent, str],
        message: str,
        level: LogLevel = LogLevel.WARNING,
        user_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
        **kwargs
    ):
        """Log security-related events with special handling."""
        extra = self._add_context(kwargs.pop('extra', {}))
        extra.update({
            'event_type': 'SECURITY',
            'security_event': str(event),
            'ip_address': ip_address,
            'flagged_user_id': str(user_id) if user_id else None
        })
        
        # Security events are always logged regardless of level
        getattr(self.logger, level.lower())(
            f"SECURITY: {message}",
            extra=extra,
            **kwargs
        )
    
    def business_event(
        self,
        event: Union[LogEvent, str],
        message: str,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        **kwargs
    ):
        """Log business events for audit trail."""
        extra = self._add_context(kwargs.pop('extra', {}))
        extra.update({
            'event_type': 'BUSINESS',
            'business_event': str(event),
            'entity_type': entity_type,
            'entity_id': str(entity_id) if entity_id else None
        })
        
        self.logger.info(f"BUSINESS: {message}", extra=extra, **kwargs)
    
    def performance_alert(
        self,
        operation: str,
        duration_ms: int,
        threshold_ms: int = 5000,
        **kwargs
    ):
        """Log performance alerts when operations exceed thresholds."""
        if duration_ms > threshold_ms:
            extra = self._add_context(kwargs.pop('extra', {}))
            extra.update({
                'event_type': 'PERFORMANCE',
                'operation': operation,
                'duration_ms': duration_ms,
                'threshold_ms': threshold_ms,
                'performance_ratio': round(duration_ms / threshold_ms, 2)
            })
            
            self.logger.warning(
                f"PERFORMANCE ALERT: {operation} took {duration_ms}ms (threshold: {threshold_ms}ms)",
                extra=extra,
                **kwargs
            )


def get_logger(name: str) -> StructuredLogger:
    """Get a structured logger instance."""
    return StructuredLogger(name)


def log_timing(operation: str, performance_threshold_ms: int = 5000):
    """
    Decorator to log operation timing with performance alerts.
    
    Args:
        operation: Operation name for logging
        performance_threshold_ms: Threshold for performance alerts (default 5s)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            # Set operation context
            token = operation_context.set(operation)
            
            try:
                logger.debug(f"Starting {operation}")
                result = await func(*args, **kwargs)
                duration = time.time() - start_time
                duration_ms = int(duration * 1000)
                
                logger.info(
                    f"Completed {operation}",
                    extra={'duration_ms': duration_ms}
                )
                
                # Check for performance issues
                logger.performance_alert(operation, duration_ms, performance_threshold_ms)
                
                return result
            except Exception as e:
                duration = time.time() - start_time
                duration_ms = int(duration * 1000)
                
                logger.error(
                    f"Failed {operation} after {duration:.2f}s: {str(e)}",
                    extra={
                        'duration_ms': duration_ms,
                        'exception_type': type(e).__name__,
                        'error_details': str(e)
                    }
                )
                raise
            finally:
                # Reset operation context
                operation_context.reset(token)
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            # Set operation context
            token = operation_context.set(operation)
            
            try:
                logger.debug(f"Starting {operation}")
                result = func(*args, **kwargs)
                duration = time.time() - start_time
                duration_ms = int(duration * 1000)
                
                logger.info(
                    f"Completed {operation}",
                    extra={'duration_ms': duration_ms}
                )
                
                # Check for performance issues
                logger.performance_alert(operation, duration_ms, performance_threshold_ms)
                
                return result
            except Exception as e:
                duration = time.time() - start_time
                duration_ms = int(duration * 1000)
                
                logger.error(
                    f"Failed {operation} after {duration:.2f}s: {str(e)}",
                    extra={
                        'duration_ms': duration_ms,
                        'exception_type': type(e).__name__,
                        'error_details': str(e)
                    }
                )
                raise
            finally:
                # Reset operation context
                operation_context.reset(token)
        
        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


def set_request_context(
    request_id: Optional[str] = None,
    user_id: Optional[UUID] = None,
    account_id: Optional[UUID] = None,
    workspace_id: Optional[UUID] = None,
    operation: Optional[str] = None
):
    """Set request context for logging."""
    if request_id:
        request_id_context.set(request_id)
    if user_id:
        user_id_context.set(user_id)
    if account_id:
        account_id_context.set(account_id)
    if workspace_id:
        workspace_id_context.set(workspace_id)
    if operation:
        operation_context.set(operation)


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
        if 'workspace_id' in self.kwargs:
            self.tokens['workspace_id'] = workspace_id_context.set(self.kwargs['workspace_id'])
        if 'operation' in self.kwargs:
            self.tokens['operation'] = operation_context.set(self.kwargs['operation'])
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
            elif key == 'workspace_id':
                workspace_id_context.reset(token)
            elif key == 'operation':
                operation_context.reset(token)


# Business event logging helpers
def log_user_event(event: LogEvent, message: str, user_id: UUID, **kwargs):
    """Log user-related business events."""
    logger = get_logger("business.user")
    logger.business_event(
        event=event,
        message=message,
        entity_type="User",
        entity_id=user_id,
        **kwargs
    )


def log_proposal_event(event: LogEvent, message: str, proposal_id: UUID, **kwargs):
    """Log proposal-related business events."""
    logger = get_logger("business.proposal")
    logger.business_event(
        event=event,
        message=message,
        entity_type="CapExProposal",
        entity_id=proposal_id,
        **kwargs
    )


def log_workflow_event(event: LogEvent, message: str, workflow_run_id: UUID, **kwargs):
    """Log workflow-related business events."""
    logger = get_logger("business.workflow")
    
    # Extract special parameters that should go into extra
    extra = kwargs.pop('extra', {})
    if 'user_id' in kwargs:
        extra['user_id'] = kwargs.pop('user_id')
    
    logger.business_event(
        event=event,
        message=message,
        entity_type="WorkflowRun",
        entity_id=workflow_run_id,
        extra=extra,
        **kwargs
    )


# Security logging helpers
def log_security_event(
    event: LogEvent,
    message: str,
    level: LogLevel = LogLevel.WARNING,
    user_id: Optional[UUID] = None,
    ip_address: Optional[str] = None,
    **kwargs
):
    """Log security events with consistent format."""
    logger = get_logger("security")
    logger.security_event(
        event=event,
        message=message,
        level=level,
        user_id=user_id,
        ip_address=ip_address,
        **kwargs
    )


def log_audit_trail(
    action: str,
    entity_type: str,
    entity_id: UUID,
    changes: Optional[Dict[str, Any]] = None,
    user_id: Optional[UUID] = None,
    **kwargs
):
    """Log audit trail for entity changes."""
    logger = get_logger("audit")
    extra = {
        'audit_action': action,
        'entity_type': entity_type,
        'entity_id': str(entity_id),
        'performed_by': str(user_id) if user_id else None
    }
    
    if changes:
        extra['changes'] = json.dumps(changes, default=str)
    
    extra.update(kwargs)
    
    logger.info(
        f"AUDIT: {action} performed on {entity_type} {entity_id}",
        extra=extra
    )