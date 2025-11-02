"""
Audit decorator for automatic audit logging of service methods.

⚠️  DEPRECATED - DO NOT USE ⚠️

This old audit system is DEPRECATED and will be removed in a future version.

USE INSTEAD: @audit_event decorator from core_platform.services.audit
See: docs/platform/audit/decorator-guide.md

MIGRATION PATH:
- Old: @audit_action("CREATE_USER", capture_args=["email"])
- New: @audit_event(event_type="user.created", entity_type="user", ...)

The new event-sourcing audit system provides:
- Dual storage (PostgreSQL + Redis Streams)
- Real-time event distribution
- Better queryability
- Comprehensive documentation

IMPORTANT: Audit logging is designed to be 100% fail-safe and non-blocking.
Audit failures will NEVER impact the regular business flow.
"""

from functools import wraps
from typing import Any, Callable, Optional, Dict, List
from uuid import UUID
import inspect
import json
import asyncio
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.base import BaseEntity
from core_platform.utils.logging import get_logger
from core_platform.utils.audit_enums import AuditSeverity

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

    FAIL-SAFE GUARANTEE: Audit failures will NEVER impact business operations.
    All audit calls are wrapped in try-catch and logged separately.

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
            # ===================================================================
            # BUSINESS LOGIC FIRST - Execute the actual method before auditing
            # ===================================================================
            result = None
            error_occurred = False
            original_exception = None

            try:
                result = await func(*args, **kwargs)
            except Exception as e:
                error_occurred = True
                original_exception = e
                # Don't audit yet - re-raise immediately to not impact flow
                # We'll try to audit in a background task after re-raising

            # ===================================================================
            # AUDIT LOGGING (Non-blocking, Fail-safe)
            # ===================================================================
            # Create audit task that runs independently
            try:
                # Extract context for audit (fail-safe)
                self = args[0] if args else None
                session = None

                # Try to find session
                try:
                    # Check function arguments first
                    for arg in args[1:]:
                        if isinstance(arg, AsyncSession):
                            session = arg
                            break
                    # Check kwargs
                    if not session and "session" in kwargs:
                        session = kwargs["session"]
                    # Check if self has session attribute (for BaseService subclasses)
                    if not session and self and hasattr(self, 'session'):
                        session = self.session
                except Exception as session_error:
                    logger.debug(f"Could not extract session for audit: {session_error}")

                if session:
                    # Schedule audit as background task (non-blocking)
                    asyncio.create_task(
                        _perform_audit_logging(
                            func=func,
                            args=args,
                            kwargs=kwargs,
                            session=session,
                            action=action,
                            result=result,
                            error_occurred=error_occurred,
                            error_message=str(original_exception) if original_exception else None,
                            entity_param=entity_param,
                            capture_args=capture_args,
                            capture_result=capture_result,
                            severity=severity,
                            alert_on_error=alert_on_error,
                            self_instance=self
                        )
                    )
                else:
                    # No session available - log warning but don't fail
                    logger.debug(f"No session found for audit in {func.__name__} - skipping audit")

            except Exception as audit_scheduling_error:
                # CRITICAL: Even scheduling the audit failed
                # Log detailed error but NEVER impact business flow
                logger.error(
                    f"AUDIT_SCHEDULE_FAILED | action={action} | function={func.__name__} | error={type(audit_scheduling_error).__name__}",
                    extra={
                        "audit_action": action,
                        "function": func.__name__,
                        "error_type": type(audit_scheduling_error).__name__,
                        "error_message": str(audit_scheduling_error)
                    },
                    exc_info=False  # Don't need full stack trace for scheduling failures
                )

            # ===================================================================
            # RETURN BUSINESS RESULT OR RE-RAISE EXCEPTION
            # ===================================================================
            if error_occurred:
                raise original_exception

            return result

        return wrapper
    return decorator


async def _perform_audit_logging(
    func: Callable,
    args: tuple,
    kwargs: dict,
    session: AsyncSession,
    action: str,
    result: Any,
    error_occurred: bool,
    error_message: Optional[str],
    entity_param: Optional[str],
    capture_args: Optional[List[str]],
    capture_result: bool,
    severity: Optional[AuditSeverity],
    alert_on_error: bool,
    self_instance: Any
):
    """
    Perform audit logging in background.

    This function is called as a background task and will NEVER block
    the main business flow. All errors are caught and logged.
    """
    try:
        # CRITICAL TODO: audit_service.AuditService has been removed (deprecated).
        # This decorator is DEPRECATED. Migrate to @audit_event from core_platform.services.audit
        # For now, audit logging will fail gracefully (by design - fail-safe).
        # The business logic will continue working normally.
        # Files using this decorator:
        #   - core_platform/services/core/membership_service.py
        #   - core_platform/services/finance/capex/proposal_service.py
        #   - core_platform/services/finance/capex/aop_project_service.py
        #   - core_platform/services/finance/budget/budget_service.py
        raise ImportError("AuditService removed - decorator deprecated, migrate to @audit_event")

        # Extract request context
        request_id = getattr(self_instance, "request_id", None) if self_instance else None
        session_id = getattr(self_instance, "session_id", None) if self_instance else None

        # Initialize audit service
        audit_service = AuditService(session)

        # Prepare audit metadata
        metadata = {
            "method": func.__name__,
            "service": self_instance.__class__.__name__ if self_instance else "Unknown",
            "request_id": request_id,
            "session_id": session_id
        }

        # Capture specified arguments (fail-safe)
        captured_args = {}
        if capture_args:
            try:
                sig = inspect.signature(func)
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()

                for arg_name in capture_args:
                    if arg_name in bound.arguments:
                        value = bound.arguments[arg_name]
                        # Serialize complex types
                        try:
                            if isinstance(value, (UUID, datetime)):
                                captured_args[arg_name] = str(value)
                            elif isinstance(value, BaseEntity):
                                captured_args[arg_name] = str(value.id)
                            elif isinstance(value, (dict, list)):
                                captured_args[arg_name] = json.dumps(value, default=str)
                            else:
                                captured_args[arg_name] = str(value)
                        except Exception:
                            captured_args[arg_name] = "<serialization_failed>"
            except Exception as arg_capture_error:
                logger.debug(f"Failed to capture arguments for audit: {arg_capture_error}")

        # Get entity if specified (fail-safe)
        entity = None
        old_values = None

        if entity_param:
            try:
                sig = inspect.signature(func)
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()

                if entity_param in bound.arguments:
                    entity = bound.arguments[entity_param]
                    if isinstance(entity, BaseEntity):
                        # Capture current state for updates
                        if "UPDATE" in action or "MODIFY" in action:
                            try:
                                old_values = {
                                    k: v for k, v in entity.__dict__.items()
                                    if not k.startswith("_")
                                }
                            except Exception:
                                old_values = None
            except Exception as entity_error:
                logger.debug(f"Failed to extract entity for audit: {entity_error}")

        # Log audit based on success or error
        if not error_occurred:
            # SUCCESS - Log successful audit
            if entity or result:
                audit_entity = None
                new_values = None

                try:
                    # SIMPLIFIED APPROACH: Check _last_entity first (set by services that return ServiceResult)
                    if self_instance and hasattr(self_instance, '_last_entity') and isinstance(self_instance._last_entity, BaseEntity):
                        audit_entity = self_instance._last_entity
                    # Fallback to other methods
                    elif entity and isinstance(entity, BaseEntity):
                        audit_entity = entity
                    elif result and isinstance(result, BaseEntity):
                        audit_entity = result
                    elif result and isinstance(result, tuple) and len(result) > 0 and isinstance(result[0], BaseEntity):
                        audit_entity = result[0]
                    else:
                        logger.debug(f"No entity found for audit action: {action}")

                    if audit_entity:
                        # Capture new values from entity
                        if capture_result:
                            try:
                                new_values = {
                                    k: v for k, v in audit_entity.__dict__.items()
                                    if not k.startswith("_")
                                }
                            except Exception:
                                new_values = None

                        try:
                            await audit_service.log_change(
                                entity=audit_entity,
                                action=action,
                                old_values=old_values,
                                new_values=new_values,
                                reason=f"Via {func.__name__}",
                                metadata={**metadata, **captured_args},
                                severity=severity
                            )

                            # Log successful audit with masked sensitive data
                            entity_type = audit_entity.__class__.__name__
                            entity_id_str = str(audit_entity.id)
                            masked_id = f"{entity_id_str[:8]}...{entity_id_str[-4:]}" if len(entity_id_str) > 12 else "****"

                            logger.info(
                                f"✅ Audit logged: {action} | Entity: {entity_type} | ID: {masked_id} | "
                                f"User: {metadata.get('performed_by', 'system')[:8]}... | "
                                f"Fields changed: {len(new_values) if new_values else 0}"
                            )
                        except Exception as log_error:
                            # CRITICAL: Audit write failed - this needs monitoring
                            logger.error(
                                f"AUDIT_WRITE_FAILED | action={action} | entity_type={audit_entity.__class__.__name__} | entity_id={audit_entity.id} | error={type(log_error).__name__}",
                                extra={
                                    "audit_action": action,
                                    "entity_type": audit_entity.__class__.__name__,
                                    "entity_id": str(audit_entity.id),
                                    "error_type": type(log_error).__name__,
                                    "error_message": str(log_error),
                                    "severity": "CRITICAL"  # For monitoring alerts
                                },
                                exc_info=True
                            )
                except Exception as audit_process_error:
                    # CRITICAL: Entire audit processing pipeline failed
                    logger.error(
                        f"AUDIT_PROCESS_FAILED | action={action} | error={type(audit_process_error).__name__}",
                        extra={
                            "audit_action": action,
                            "error_type": type(audit_process_error).__name__,
                            "error_message": str(audit_process_error),
                            "severity": "CRITICAL",
                            "has_entity": entity is not None,
                            "has_result": result is not None
                        },
                        exc_info=True
                    )
        else:
            # ERROR - Log error audit
            if alert_on_error:
                logger.error(
                    f"Error in audited method {func.__name__}: {error_message}",
                    extra=metadata,
                    exc_info=False  # Already logged in main flow
                )

                # Try to create error audit log (fail-safe)
                if entity and isinstance(entity, BaseEntity):
                    try:
                        await audit_service.log_change(
                            entity=entity,
                            action=f"{action}_ERROR",
                            old_values=old_values,
                            new_values={"error": error_message},
                            reason=f"Error in {func.__name__}: {error_message}",
                            metadata={**metadata, **captured_args},
                            severity=AuditSeverity.CRITICAL,
                            alert=True
                        )
                    except Exception as error_audit_failure:
                        logger.warning(
                            f"Failed to create error audit log: {error_audit_failure}",
                            exc_info=True
                        )

    except Exception as audit_error:
        # CATASTROPHIC: Complete audit failure - should trigger immediate alert
        logger.critical(
            f"AUDIT_CATASTROPHIC_FAILURE | action={action} | function={func.__name__} | error={type(audit_error).__name__}",
            extra={
                "audit_action": action,
                "function": func.__name__,
                "error_type": type(audit_error).__name__,
                "error_message": str(audit_error),
                "severity": "CATASTROPHIC",
                "alert": True  # Flag for monitoring system
            },
            exc_info=True
        )


def audit_query(
    action: str = "QUERY",
    log_params: bool = True,
    log_results_count: bool = True
):
    """
    Decorator for auditing query operations.

    Lighter weight than audit_action, focused on read operations.
    FAIL-SAFE: Does not impact query execution.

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

            # EXECUTE QUERY FIRST (fail-safe)
            result = None
            error_occurred = False
            original_exception = None

            try:
                result = await func(*args, **kwargs)
            except Exception as e:
                error_occurred = True
                original_exception = e

            # AUDIT IN BACKGROUND (fail-safe, non-blocking)
            try:
                self = args[0] if args else None

                metadata = {
                    "method": func.__name__,
                    "service": self.__class__.__name__ if self else "Unknown",
                    "timestamp": start_time.isoformat()
                }

                # Capture parameters if requested
                if log_params:
                    try:
                        sig = inspect.signature(func)
                        bound = sig.bind(*args, **kwargs)
                        bound.apply_defaults()

                        params = {
                            k: str(v) for k, v in bound.arguments.items()
                            if k not in ["self", "session"] and not k.startswith("_")
                        }
                        metadata["params"] = params
                    except Exception:
                        pass

                if not error_occurred:
                    # Log results count
                    if log_results_count and result:
                        try:
                            if isinstance(result, list):
                                metadata["result_count"] = len(result)
                            elif isinstance(result, tuple) and len(result) == 2:
                                metadata["result_count"] = result[1]
                        except Exception:
                            pass

                    # Calculate duration
                    duration = (datetime.now(timezone.utc) - start_time).total_seconds()
                    metadata["duration_seconds"] = duration

                    logger.info(f"Query audit: {action}", extra=metadata)
                else:
                    # Log error
                    metadata["error"] = str(original_exception)
                    metadata["duration_seconds"] = (
                        datetime.now(timezone.utc) - start_time
                    ).total_seconds()

                    logger.error(f"Query error: {action}", extra=metadata, exc_info=False)

            except Exception as audit_error:
                logger.debug(f"Query audit logging failed: {audit_error}")

            # Return result or raise exception
            if error_occurred:
                raise original_exception

            return result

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
    FAIL-SAFE: Security auditing failures do not block operations.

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
            # Use audit_action with security-specific defaults
            try:
                param_names = list(inspect.signature(func).parameters.keys())[1:]
            except Exception:
                param_names = []

            return await audit_action(
                action=action,
                capture_args=param_names,
                severity=AuditSeverity.CRITICAL,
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
    FAIL-SAFE: Financial auditing failures do not block transactions.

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

            # Use HIGH severity for financial operations
            return await audit_action(
                action=action,
                capture_args=capture_args,
                severity=AuditSeverity.HIGH,
                alert_on_error=True
            )(func)(*args, **kwargs)

        return wrapper
    return decorator
