"""
Service-level logging patterns and utilities.

Provides consistent logging patterns for services with business event tracking.
"""

import time
from typing import Any, Callable, Dict, List, Optional, Type, Union
from functools import wraps
from uuid import UUID
from datetime import datetime, timezone
from enum import Enum

from core_platform.utils.logging import (
    get_logger,
    LogEvent,
    LogLevel,
    log_proposal_event,
    log_workflow_event,
    log_user_event,
    log_audit_trail,
    log_security_event
)
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException,
    UnauthorizedException,
    ForbiddenException,
    BusinessException
)
from core_platform.exceptions.enhanced import (
    EnhancedException,
    ErrorContext,
    with_error_context,
    with_retry
)


class ServiceOperation(str, Enum):
    """Standard service operations for consistent logging."""
    CREATE = "CREATE"
    READ = "READ"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    LIST = "LIST"
    SEARCH = "SEARCH"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    SUBMIT = "SUBMIT"
    CANCEL = "CANCEL"
    EXECUTE = "EXECUTE"
    VALIDATE = "VALIDATE"
    AUTHENTICATE = "AUTHENTICATE"
    AUTHORIZE = "AUTHORIZE"


def log_service_operation(
    operation: ServiceOperation,
    entity_type: str,
    entity_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
    performance_threshold_ms: int = 3000
):
    """
    Decorator for logging service operations with business context.
    
    Args:
        operation: Type of operation being performed
        entity_type: Type of entity being operated on
        entity_id: Specific entity ID (if applicable)
        user_id: User performing the operation
        performance_threshold_ms: Performance threshold for alerts
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            # Extract entity ID from arguments if not provided
            actual_entity_id = entity_id
            if not actual_entity_id and len(args) > 1:
                # Try to extract from common parameter patterns
                if hasattr(args[1], '__class__') and hasattr(args[1], 'hex'):
                    # Looks like a UUID
                    actual_entity_id = args[1]
                elif isinstance(args[1], dict) and 'id' in args[1]:
                    actual_entity_id = args[1]['id']
            
            operation_name = f"{operation.value}_{entity_type}".lower()
            
            try:
                # Log operation start
                logger.info(
                    f"Starting {operation.value} operation on {entity_type}",
                    extra={
                        'operation': operation.value,
                        'entity_type': entity_type,
                        'entity_id': str(actual_entity_id) if actual_entity_id else None,
                        'user_id': str(user_id) if user_id else None,
                        'function': func.__name__,
                        'module': func.__module__
                    }
                )
                
                result = await func(*args, **kwargs)
                
                # Calculate duration
                duration_ms = int((time.time() - start_time) * 1000)
                
                # Log successful completion
                logger.info(
                    f"Completed {operation.value} operation on {entity_type}",
                    extra={
                        'operation': operation.value,
                        'entity_type': entity_type,
                        'entity_id': str(actual_entity_id) if actual_entity_id else None,
                        'user_id': str(user_id) if user_id else None,
                        'duration_ms': duration_ms,
                        'success': True
                    }
                )
                
                # Log business events for important operations
                await _log_business_event(
                    operation, entity_type, actual_entity_id, user_id, result
                )
                
                # Performance monitoring
                if duration_ms > performance_threshold_ms:
                    logger.performance_alert(
                        operation=operation_name,
                        duration_ms=duration_ms,
                        threshold_ms=performance_threshold_ms,
                        extra={
                            'entity_type': entity_type,
                            'entity_id': str(actual_entity_id) if actual_entity_id else None
                        }
                    )
                
                return result
                
            except Exception as e:
                duration_ms = int((time.time() - start_time) * 1000)
                
                # Log operation failure
                logger.error(
                    f"Failed {operation.value} operation on {entity_type}: {str(e)}",
                    extra={
                        'operation': operation.value,
                        'entity_type': entity_type,
                        'entity_id': str(actual_entity_id) if actual_entity_id else None,
                        'user_id': str(user_id) if user_id else None,
                        'duration_ms': duration_ms,
                        'success': False,
                        'error_type': type(e).__name__,
                        'error_message': str(e)
                    }
                )
                
                # Log security events for auth failures
                if isinstance(e, (UnauthorizedException, ForbiddenException)):
                    log_security_event(
                        event=LogEvent.PERMISSION_DENIED,
                        message=f"{operation.value} operation denied on {entity_type}",
                        level=LogLevel.WARNING,
                        user_id=user_id,
                        extra={
                            'entity_type': entity_type,
                            'entity_id': str(actual_entity_id) if actual_entity_id else None,
                            'operation': operation.value
                        }
                    )
                
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # Similar implementation for sync functions
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            actual_entity_id = entity_id
            if not actual_entity_id and len(args) > 1:
                if hasattr(args[1], '__class__') and hasattr(args[1], 'hex'):
                    actual_entity_id = args[1]
                elif isinstance(args[1], dict) and 'id' in args[1]:
                    actual_entity_id = args[1]['id']
            
            operation_name = f"{operation.value}_{entity_type}".lower()
            
            try:
                logger.info(
                    f"Starting {operation.value} operation on {entity_type}",
                    extra={
                        'operation': operation.value,
                        'entity_type': entity_type,
                        'entity_id': str(actual_entity_id) if actual_entity_id else None,
                        'user_id': str(user_id) if user_id else None
                    }
                )
                
                result = func(*args, **kwargs)
                
                duration_ms = int((time.time() - start_time) * 1000)
                
                logger.info(
                    f"Completed {operation.value} operation on {entity_type}",
                    extra={
                        'operation': operation.value,
                        'entity_type': entity_type,
                        'entity_id': str(actual_entity_id) if actual_entity_id else None,
                        'duration_ms': duration_ms,
                        'success': True
                    }
                )
                
                if duration_ms > performance_threshold_ms:
                    logger.performance_alert(
                        operation=operation_name,
                        duration_ms=duration_ms,
                        threshold_ms=performance_threshold_ms
                    )
                
                return result
                
            except Exception as e:
                duration_ms = int((time.time() - start_time) * 1000)
                
                logger.error(
                    f"Failed {operation.value} operation on {entity_type}: {str(e)}",
                    extra={
                        'operation': operation.value,
                        'entity_type': entity_type,
                        'entity_id': str(actual_entity_id) if actual_entity_id else None,
                        'duration_ms': duration_ms,
                        'success': False,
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


async def _log_business_event(
    operation: ServiceOperation,
    entity_type: str,
    entity_id: Optional[UUID],
    user_id: Optional[UUID],
    result: Any
):
    """Log business events for audit trail."""
    
    if not entity_id:
        return
    
    # Map operations to log events
    event_mapping = {
        (ServiceOperation.CREATE, 'CapExProposal'): LogEvent.PROPOSAL_CREATED,
        (ServiceOperation.SUBMIT, 'CapExProposal'): LogEvent.PROPOSAL_SUBMITTED,
        (ServiceOperation.APPROVE, 'CapExProposal'): LogEvent.PROPOSAL_APPROVED,
        (ServiceOperation.REJECT, 'CapExProposal'): LogEvent.PROPOSAL_REJECTED,
        (ServiceOperation.EXECUTE, 'WorkflowRun'): LogEvent.WORKFLOW_STARTED,
        (ServiceOperation.AUTHENTICATE, 'User'): LogEvent.USER_LOGIN,
    }
    
    event_key = (operation, entity_type)
    if event_key in event_mapping:
        event = event_mapping[event_key]
        message = f"{operation.value} performed on {entity_type} {entity_id}"
        
        # Use appropriate logging function based on entity type
        if entity_type == 'CapExProposal':
            log_proposal_event(event, message, entity_id, user_id=str(user_id) if user_id else None)
        elif entity_type == 'WorkflowRun':
            log_workflow_event(event, message, entity_id, user_id=str(user_id) if user_id else None)
        elif entity_type == 'User':
            log_user_event(event, message, entity_id)
        
        # Also log audit trail for state changes
        if operation in [ServiceOperation.CREATE, ServiceOperation.UPDATE, ServiceOperation.DELETE]:
            log_audit_trail(
                action=operation.value,
                entity_type=entity_type,
                entity_id=entity_id,
                user_id=user_id
            )


class ServiceLogger:
    """
    Service-specific logger with business context.
    
    Provides consistent logging patterns for service classes.
    """
    
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.logger = get_logger(f"service.{service_name}")
    
    def log_validation_error(
        self,
        field: str,
        value: Any,
        rule: str,
        entity_type: Optional[str] = None
    ):
        """Log validation errors with context."""
        self.logger.warning(
            f"Validation failed for {field}: {rule}",
            extra={
                'service': self.service_name,
                'validation_field': field,
                'validation_rule': rule,
                'provided_value': str(value)[:100],  # Limit length
                'entity_type': entity_type
            }
        )
    
    def log_business_rule_violation(
        self,
        rule: str,
        entity_type: str,
        entity_id: Optional[UUID] = None,
        context: Optional[Dict[str, Any]] = None
    ):
        """Log business rule violations."""
        self.logger.warning(
            f"Business rule violation: {rule}",
            extra={
                'service': self.service_name,
                'business_rule': rule,
                'entity_type': entity_type,
                'entity_id': str(entity_id) if entity_id else None,
                'rule_context': context or {}
            }
        )
    
    def log_permission_check(
        self,
        permission: str,
        user_id: UUID,
        resource_type: str,
        resource_id: Optional[UUID] = None,
        granted: bool = True
    ):
        """Log permission checks for security auditing."""
        level = "info" if granted else "warning"
        
        getattr(self.logger, level)(
            f"Permission check: {permission} {'granted' if granted else 'denied'}",
            extra={
                'service': self.service_name,
                'permission': permission,
                'user_id': str(user_id),
                'resource_type': resource_type,
                'resource_id': str(resource_id) if resource_id else None,
                'access_granted': granted
            }
        )
        
        if not granted:
            log_security_event(
                event=LogEvent.PERMISSION_DENIED,
                message=f"Permission {permission} denied for user {user_id}",
                level=LogLevel.WARNING,
                user_id=user_id,
                extra={
                    'service': self.service_name,
                    'permission': permission,
                    'resource_type': resource_type,
                    'resource_id': str(resource_id) if resource_id else None
                }
            )
    
    def log_external_service_call(
        self,
        service_name: str,
        operation: str,
        duration_ms: Optional[int] = None,
        success: bool = True,
        error: Optional[str] = None
    ):
        """Log external service interactions."""
        level = "info" if success else "error"
        
        extra_data = {
            'service': self.service_name,
            'external_service': service_name,
            'operation': operation,
            'success': success
        }
        
        if duration_ms is not None:
            extra_data['duration_ms'] = duration_ms
        
        if error:
            extra_data['error'] = error
        
        getattr(self.logger, level)(
            f"External service call: {service_name}.{operation} {'succeeded' if success else 'failed'}",
            event=LogEvent.EXTERNAL_API_CALL,
            extra=extra_data
        )
    
    def log_data_consistency_check(
        self,
        check_type: str,
        entity_type: str,
        entity_id: UUID,
        passed: bool,
        details: Optional[Dict[str, Any]] = None
    ):
        """Log data consistency checks."""
        level = "info" if passed else "error"
        
        getattr(self.logger, level)(
            f"Data consistency check {check_type}: {'passed' if passed else 'failed'}",
            extra={
                'service': self.service_name,
                'consistency_check': check_type,
                'entity_type': entity_type,
                'entity_id': str(entity_id),
                'check_passed': passed,
                'check_details': details or {}
            }
        )


def create_service_logger(service_name: str) -> ServiceLogger:
    """Factory function to create service loggers."""
    return ServiceLogger(service_name)


# Decorator combinations for common service patterns
def logged_service_method(
    operation: ServiceOperation,
    entity_type: str,
    with_retry_on_failure: bool = False,
    capture_input: bool = False,
    performance_threshold_ms: int = 3000
):
    """
    Combined decorator for comprehensive service method logging.
    
    Combines operation logging, error handling, and optional retry logic.
    """
    def decorator(func: Callable) -> Callable:
        # Apply decorators in reverse order (innermost first)
        decorated_func = func
        
        # Add error context capture
        decorated_func = with_error_context(
            operation=f"{operation.value}_{entity_type}",
            capture_input=capture_input,
            capture_performance=True
        )(decorated_func)
        
        # Add retry logic if requested
        if with_retry_on_failure:
            decorated_func = with_retry(
                max_retries=2,
                backoff_seconds=1.0,
                exponential_backoff=True,
                operation_name=f"{operation.value}_{entity_type}"
            )(decorated_func)
        
        # Add service operation logging
        decorated_func = log_service_operation(
            operation=operation,
            entity_type=entity_type,
            performance_threshold_ms=performance_threshold_ms
        )(decorated_func)
        
        return decorated_func
    
    return decorator