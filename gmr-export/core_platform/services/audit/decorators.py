"""
Audit Event Decorators - Automatic event emission for service methods.

Usage:
    @audit_event(
        event_type="workspace.created",
        entity_type="workspace",
        extract_entity_id=lambda result: result.data.get("id"),
        extract_payload=lambda args, kwargs, result: result.data
    )
    async def create_workspace(self, account_id, data):
        # Business logic
        return ServiceResult.success_result(data=workspace_dict)

The decorator automatically:
- Emits audit event after successful method execution
- Extracts entity_id, payload, and context from method execution
- Publishes to both PostgreSQL and Redis Streams
- Handles errors gracefully (never fails business logic)
"""

import asyncio
from functools import wraps
from typing import Callable, Optional, Dict, Any, Union
from uuid import UUID
import inspect

from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def audit_event(
    event_type: str,
    entity_type: str,
    extract_entity_id: Optional[Callable] = None,
    extract_payload: Optional[Callable] = None,
    extract_account_id: Optional[Callable] = None,
    extract_actor_id: Optional[Callable] = None,
    enabled: bool = True
):
    """
    Decorator to automatically emit audit events for service methods.

    All service methods must return ServiceResult. The decorator emits audit events
    only for successful operations (result.success == True).

    Args:
        event_type: Event type (e.g., "workspace.created", "proposal.created")
        entity_type: Entity type (e.g., "workspace", "proposal")
        extract_entity_id: Function to extract entity_id from result
            Signature: (result: ServiceResult) -> UUID
            Default: result.data.get("id") or result.data.id
        extract_payload: Function to extract payload from execution context
            Signature: (args, kwargs, result: ServiceResult) -> Dict
            Default: result.data
        extract_account_id: Function to extract account_id from args/kwargs/result
            Signature: (args, kwargs, result) -> UUID
            Default: kwargs.get("account_id") or args[1] or result.data.get("account_id")
        extract_actor_id: Function to extract actor_id from context
            Signature: (args, kwargs) -> Optional[UUID]
            Default: None (system events)
        enabled: Whether to emit events (useful for testing/dev)

    Example:
        @audit_event(
            event_type="proposal.created",
            entity_type="proposal",
            extract_entity_id=lambda result: result.data.id,
            extract_payload=lambda args, kwargs, result: {
                "name": result.data.name,
                "amount": str(result.data.amount),
                "status": result.data.status
            },
            extract_actor_id=lambda args, kwargs: kwargs.get("created_by")
        )
        async def create_proposal(self, session, name, amount, created_by, account_id):
            proposal = CapExProposal(...)
            return ServiceResult.success_result("Proposal created", proposal)
    """

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Execute the original function first
            result = await func(*args, **kwargs)

            # Only emit events if enabled and function succeeded
            if not enabled:
                return result

            if not isinstance(result, ServiceResult) or not result.success:
                # Don't emit events for failed operations
                return result

            # Emit event in background (fire-and-forget, non-blocking)
            asyncio.create_task(
                _emit_audit_event(
                    event_type=event_type,
                    entity_type=entity_type,
                    args=args,
                    kwargs=kwargs,
                    result=result,
                    extract_entity_id_fn=extract_entity_id,
                    extract_payload_fn=extract_payload,
                    extract_account_id_fn=extract_account_id,
                    extract_actor_id_fn=extract_actor_id
                )
            )

            return result

        return wrapper

    return decorator


def _safe_get(obj, key, default=None):
    """Safely get a value from either a dict or an object attribute."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


async def _emit_audit_event(
    event_type: str,
    entity_type: str,
    args: tuple,
    kwargs: dict,
    result: ServiceResult,
    extract_entity_id_fn: Optional[Callable],
    extract_payload_fn: Optional[Callable],
    extract_account_id_fn: Optional[Callable],
    extract_actor_id_fn: Optional[Callable]
):
    """
    Internal function to emit audit event.

    Runs in background task, never raises exceptions to caller.
    """
    try:
        # Extract entity_id
        if extract_entity_id_fn:
            entity_id = extract_entity_id_fn(result)
        else:
            # Default: result.data.id or result.data["id"]
            entity_id = _safe_get(result.data, "id") if hasattr(result, 'data') and result.data else None

        if not entity_id:
            logger.warning(
                f"Cannot emit audit event - entity_id not found | event_type={event_type}",
                extra={"event_type": event_type, "entity_type": entity_type}
            )
            return

        # Ensure entity_id is UUID
        if isinstance(entity_id, str):
            entity_id = UUID(entity_id)

        # Extract account_id
        if extract_account_id_fn:
            account_id = extract_account_id_fn(args, kwargs, result)
        else:
            # Default: Try multiple sources in order
            # 1. kwargs.get("account_id")
            account_id = kwargs.get("account_id")

            # 2. Second arg (args[1], after self)
            if not account_id and len(args) > 1:
                potential_account_id = args[1]
                if isinstance(potential_account_id, UUID):
                    account_id = potential_account_id

            # 3. result.data.account_id or result.data["account_id"]
            if not account_id and hasattr(result, 'data') and result.data:
                account_id_str = _safe_get(result.data, "account_id")
                if account_id_str:
                    try:
                        account_id = UUID(account_id_str) if isinstance(account_id_str, str) else account_id_str
                    except (ValueError, TypeError):
                        pass

        if not account_id:
            logger.warning(
                f"Cannot emit audit event - account_id not found | event_type={event_type}",
                extra={"event_type": event_type, "entity_id": str(entity_id)}
            )
            return

        # Ensure account_id is UUID
        if isinstance(account_id, str):
            account_id = UUID(account_id)

        # Extract payload
        if extract_payload_fn:
            payload = extract_payload_fn(args, kwargs, result)
        else:
            # Default: result.data
            payload = result.data if hasattr(result, 'data') and result.data else {}

        # Extract actor_id (optional)
        actor_id = None
        if extract_actor_id_fn:
            actor_id = extract_actor_id_fn(args, kwargs)
            if actor_id and isinstance(actor_id, str):
                actor_id = UUID(actor_id)

        # Extract metadata from kwargs if available
        metadata = kwargs.get("metadata") or kwargs.get("request_metadata")

        # entity_audit_id not used in background audit - entity-specific logs are separate
        entity_audit_id = None

        # Get session from first arg (self should be a service with session)
        service_instance = args[0] if args else None
        if not service_instance or not hasattr(service_instance, 'session'):
            logger.warning(
                f"Cannot emit audit event - no session found | event_type={event_type}",
                extra={"event_type": event_type}
            )
            return

        # Create a NEW session for the background task
        # DO NOT use service_instance.session - it may be closed by the time this runs
        from core_platform.db.async_session import get_async_session

        async for session in get_async_session():
            try:
                # Create EventStoreService and emit event
                event_service = EventStoreService(session)
                await event_service.store_event(
                    event_type=event_type,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    account_id=account_id,
                    payload=payload,
                    actor_id=actor_id,
                    metadata=metadata,
                    entity_audit_id=entity_audit_id
                )
                # Commit the session
                await session.commit()
            except Exception as e:
                await session.rollback()
                raise
            finally:
                await session.close()
            break  # Only iterate once

        logger.debug(
            f"✅ Audit event emitted | type={event_type} | entity={entity_id}",
            extra={
                "event_type": event_type,
                "entity_type": entity_type,
                "entity_id": str(entity_id)
            }
        )

    except Exception as e:
        # NEVER let audit failures affect business logic
        logger.error(
            f"❌ Failed to emit audit event | type={event_type} | error={type(e).__name__}",
            extra={
                "event_type": event_type,
                "entity_type": entity_type,
                "error_type": type(e).__name__,
                "error_message": str(e)
            },
            exc_info=True
        )
        # Swallow the exception - audit failures should never break business logic
