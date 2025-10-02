"""
Audit decorator for automatic audit logging of service methods.

Provides transparent audit trail for all critical operations.
"""

from functools import wraps
from typing import Any, Callable, Optional, Dict, List
from uuid import UUID
import inspect
import json
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from ..services.audit_service import AuditService, AuditSeverity
from core_platform.entities.base import BaseEntity
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def audit_action(
    action: str,
    entity_param: str = None,
    capture_args: Optional[List[str]] = None,
    capture_result: bool = True,
    severity: Optional[AuditSeverity] = None,
    alert_on_error: bool = True
):
    """
    Decorator to automatically audit service method calls.
    
    Args:
        action: The audit action name (e.g., "CREATE_USER", "UPDATE_ACCOUNT")
        entity_param: Parameter name containing the entity to audit
        capture_args: List of argument names to capture in audit
        capture_result: Whether to capture the method result
        severity: Override severity level
        alert_on_error: Send alert if method raises exception
        
    Example:
        @audit_action("CREATE_USER", capture_args=["email", "role"])
        async def create_user(self, session, email, role, ...):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Get self (service instance)
            self = args[0] if args else None
            
            # Extract session from arguments
            session = None
            for arg in args[1:]:
                if isinstance(arg, AsyncSession):
                    session = arg
                    break
            if not session and "session" in kwargs:
                session = kwargs["session"]
            
            if not session:
                logger.warning(f"No session found for audit in {func.__name__}")
                return await func(*args, **kwargs)
            
            # Initialize audit service (only takes session)
            request_id = getattr(self, "request_id", None) if self else None
            session_id = getattr(self, "session_id", None) if self else None
            audit_service = AuditService(session)
            
            # Prepare audit metadata
            metadata = {
                "method": func.__name__,
                "service": self.__class__.__name__ if self else "Unknown",
                "request_id": request_id,
                "session_id": session_id
            }
            
            # Capture specified arguments
            captured_args = {}
            if capture_args:
                sig = inspect.signature(func)
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                
                for arg_name in capture_args:
                    if arg_name in bound.arguments:
                        value = bound.arguments[arg_name]
                        # Serialize complex types
                        if isinstance(value, (UUID, datetime)):
                            captured_args[arg_name] = str(value)
                        elif isinstance(value, BaseEntity):
                            captured_args[arg_name] = str(value.id)
                        elif isinstance(value, (dict, list)):
                            captured_args[arg_name] = json.dumps(value, default=str)
                        else:
                            captured_args[arg_name] = str(value)
            
            # Get entity if specified
            entity = None
            old_values = None
            
            if entity_param:
                sig = inspect.signature(func)
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                
                if entity_param in bound.arguments:
                    entity = bound.arguments[entity_param]
                    if isinstance(entity, BaseEntity):
                        # Capture current state for updates
                        if "UPDATE" in action or "MODIFY" in action:
                            old_values = {
                                k: v for k, v in entity.__dict__.items()
                                if not k.startswith("_")
                            }
            
            # Execute the method
            error_occurred = False
            error_message = None
            result = None
            
            try:
                result = await func(*args, **kwargs)
                
                # Log successful audit
                if entity or result:
                    audit_entity = None
                    new_values = None
                    
                    # Determine what to audit
                    if entity and isinstance(entity, BaseEntity):
                        audit_entity = entity
                        # Capture new state for updates
                        if old_values:
                            new_values = {
                                k: v for k, v in entity.__dict__.items()
                                if not k.startswith("_")
                            }
                    elif result and isinstance(result, BaseEntity):
                        audit_entity = result
                        if capture_result:
                            new_values = {
                                k: v for k, v in result.__dict__.items()
                                if not k.startswith("_")
                            }
                    elif result and isinstance(result, tuple):
                        # Check if first element is an entity
                        if result and isinstance(result[0], BaseEntity):
                            audit_entity = result[0]
                    
                    if audit_entity:
                        await audit_service.log_change(
                            entity=audit_entity,
                            action=action,
                            old_values=old_values,
                            new_values=new_values,
                            reason=f"Via {func.__name__}",
                            metadata={**metadata, **captured_args},
                            severity=severity
                        )
                        
                        logger.debug(
                            f"Audit logged: {action} on {audit_entity.__class__.__name__} {audit_entity.id}"
                        )
                
                return result
                
            except Exception as e:
                error_occurred = True
                error_message = str(e)
                
                # Log error audit
                if alert_on_error:
                    logger.error(
                        f"Error in audited method {func.__name__}: {e}",
                        extra=metadata,
                        exc_info=True
                    )
                    
                    # Try to create error audit log
                    if entity and isinstance(entity, BaseEntity):
                        try:
                            await audit_service.log_change(
                                entity=entity,
                                action=f"{action}_ERROR",
                                old_values=old_values,
                                new_values={"error": error_message},
                                reason=f"Error in {func.__name__}: {error_message}",
                                metadata={**metadata, **captured_args},
                                severity=AuditSeverity.CRITICAL,  # Errors are critical
                                alert=True
                            )
                        except Exception as audit_error:
                            logger.error(
                                f"Failed to create error audit log: {audit_error}"
                            )
                
                # Re-raise the original exception
                raise
                
        return wrapper
    return decorator


def audit_query(
    action: str = "QUERY",
    log_params: bool = True,
    log_results_count: bool = True
):
    """
    Decorator for auditing query operations.
    
    Lighter weight than audit_action, focused on read operations.
    
    Args:
        action: The query action name
        log_params: Log query parameters
        log_results_count: Log number of results
        
    Example:
        @audit_query("LIST_USERS")
        async def list_users(self, filters):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            start_time = datetime.now(timezone.utc)
            
            # Get self
            self = args[0] if args else None
            
            # Prepare metadata
            metadata = {
                "method": func.__name__,
                "service": self.__class__.__name__ if self else "Unknown",
                "timestamp": start_time.isoformat()
            }
            
            # Capture parameters if requested
            if log_params:
                sig = inspect.signature(func)
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                
                # Exclude self and session
                params = {
                    k: str(v) for k, v in bound.arguments.items()
                    if k not in ["self", "session"] and not k.startswith("_")
                }
                metadata["params"] = params
            
            try:
                # Execute query
                result = await func(*args, **kwargs)
                
                # Log results count
                if log_results_count and result:
                    if isinstance(result, list):
                        metadata["result_count"] = len(result)
                    elif isinstance(result, tuple) and len(result) == 2:
                        # Assume (results, count) pattern
                        metadata["result_count"] = result[1]
                
                # Calculate duration
                duration = (datetime.now(timezone.utc) - start_time).total_seconds()
                metadata["duration_seconds"] = duration
                
                # Log successful query
                logger.info(
                    f"Query audit: {action}",
                    extra=metadata
                )
                
                return result
                
            except Exception as e:
                # Log query error
                metadata["error"] = str(e)
                metadata["duration_seconds"] = (
                    datetime.now(timezone.utc) - start_time
                ).total_seconds()
                
                logger.error(
                    f"Query error: {action}",
                    extra=metadata,
                    exc_info=True
                )
                
                raise
                
        return wrapper
    return decorator


def audit_security(
    action: str,
    capture_context: bool = True,
    always_alert: bool = False
):
    """
    Specialized decorator for security-critical operations.
    
    Always uses SECURITY severity and can trigger immediate alerts.
    
    Args:
        action: Security action name
        capture_context: Capture full security context
        always_alert: Always send security alert
        
    Example:
        @audit_security("PASSWORD_RESET")
        async def reset_password(self, user_id, new_password):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # This is a specialized version of audit_action
            # with security-specific defaults
            return await audit_action(
                action=action,
                capture_args=list(inspect.signature(func).parameters.keys())[1:],
                severity=AuditSeverity.CRITICAL,  # Security operations are critical
                alert_on_error=True
            )(func)(*args, **kwargs)
            
        return wrapper
    return decorator


def audit_financial(
    action: str,
    amount_param: Optional[str] = None,
    currency_param: Optional[str] = None
):
    """
    Specialized decorator for financial operations.
    
    Captures monetary amounts and ensures compliance tracking.
    
    Args:
        action: Financial action name
        amount_param: Parameter containing amount
        currency_param: Parameter containing currency
        
    Example:
        @audit_financial("APPROVE_INVOICE", amount_param="amount")
        async def approve_invoice(self, invoice_id, amount):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            # Capture financial parameters
            capture_args = ["amount", "currency", "invoice_id", "proposal_id"]
            
            if amount_param:
                capture_args.append(amount_param)
            if currency_param:
                capture_args.append(currency_param)
            
            # Use WARNING severity for financial operations
            return await audit_action(
                action=action,
                capture_args=capture_args,
                severity=AuditSeverity.WARNING,
                alert_on_error=True
            )(func)(*args, **kwargs)
            
        return wrapper
    return decorator