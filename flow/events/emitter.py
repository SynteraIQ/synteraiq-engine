"""
Event ingestion helpers for the workflow event system.

Provides durable event persistence (`emit_event`) and an optional
`broadcast_event` helper for legacy Temporal signaling flows.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple, Union
from uuid import UUID

from temporalio.client import Client

from core_platform.db.async_session import get_async_session_context
from core_platform.entities.workflow.workflow_event import WorkflowEvent
from core_platform.services.workflow.execution import WorkflowEventIngestionService
from flow.events.base import EventContext, EventEnvelope, EventMetadata, EventNotFoundError
from flow.events.registry import event_registry

logger = logging.getLogger(__name__)


async def _prepare_event(
    event_name: str,
    payload: Dict[str, Any],
    context: Optional[Union[EventContext, Dict[str, Any]]],
) -> Tuple[EventEnvelope, EventMetadata]:
    """
    Validate event registration, payload, and context producing envelope+metadata.
    """
    if not event_registry.is_registered(event_name):
        raise EventNotFoundError(event_name)

    event_cls = event_registry.get_event_class(event_name)
    envelope = event_cls.build_envelope(payload, context)
    metadata = event_registry.get_event_metadata(event_name)
    return envelope, metadata


async def persist_event(
    *,
    event_name: str,
    payload: Dict[str, Any],
    context: Optional[Union[EventContext, Dict[str, Any]]] = None,
    priority: int = 0,
    source: Optional[str] = None,
    target_workflow_id: Optional[str] = None,
    target_workflow_type: Optional[str] = None,
) -> WorkflowEvent:
    """
    Persist an event into `workflow_events` and return the stored entity.

    Args:
        event_name: Registered event identifier.
        payload: Event payload data.
        context: Optional context dictionary or EventContext.
        priority: Queue priority (lower numbers processed first).
        source: Optional identifier of the emitting component.
        target_workflow_id: Optional target Temporal workflow id.
        target_workflow_type: Optional workflow type filter.
    """
    envelope, metadata = await _prepare_event(event_name, payload, context)

    async with get_async_session_context() as session:
        service = WorkflowEventIngestionService(session)
        workflow_event = await service.enqueue_event(
            envelope=envelope,
            metadata=metadata,
            priority=priority,
            source=source or "flow.events.emitter",
            target_workflow_id=target_workflow_id,
            target_workflow_type=target_workflow_type,
        )

    logger.info(
        "Workflow event persisted",
        extra={
            "event_id": str(workflow_event.id),
            "event_name": event_name,
            "priority": priority,
            "source": source,
        },
    )

    return workflow_event


async def emit_event(
    event_name: str,
    payload: Dict[str, Any],
    *,
    context: Optional[Union[EventContext, Dict[str, Any]]] = None,
    priority: int = 0,
    source: Optional[str] = None,
    target_workflow_id: Optional[str] = None,
    target_workflow_type: Optional[str] = None,
) -> UUID:
    """
    Persist an event to the durable workflow event store.

    Returns:
        UUID identifier of the persisted event.
    """
    workflow_event = await persist_event(
        event_name=event_name,
        payload=payload,
        context=context,
        priority=priority,
        source=source,
        target_workflow_id=target_workflow_id,
        target_workflow_type=target_workflow_type,
    )
    return workflow_event.id


async def broadcast_event(
    event_name: str,
    payload: Dict[str, Any],
    *,
    context: Optional[Union[EventContext, Dict[str, Any]]] = None,
    priority: int = 0,
    source: Optional[str] = None,
    workflow_type: Optional[str] = None,
    client: Optional[Client] = None,
) -> Dict[str, Any]:
    """
    Persist the event and signal all running workflows (legacy helper).

    Returns a summary dictionary including the persisted event id and
    signal delivery metrics.
    """
    logger.info("Broadcasting event '%s'", event_name)

    result: Dict[str, Any] = {
        "event_name": event_name,
        "event_id": None,
        "validated": False,
        "workflows_found": 0,
        "signals_sent": 0,
        "errors": [],
    }

    try:
        workflow_event = await persist_event(
            event_name=event_name,
            payload=payload,
            context=context,
            priority=priority,
            source=source or "flow.events.broadcast",
        )
        result["event_id"] = str(workflow_event.id)
        result["validated"] = True
        metadata = event_registry.get_event_metadata(event_name)
        signal_name = metadata.signal_name or event_name
    except Exception as exc:  # noqa: BLE001 - return typed error
        logger.error("Failed to persist event '%s': %s", event_name, exc)
        result["errors"].append(str(exc))
        return result

    # Acquire Temporal client if needed
    if client is None:
        try:
            from flow.temporal.client import get_temporal_client

            client = await get_temporal_client()
        except Exception as exc:  # noqa: BLE001
            error = f"Failed to get Temporal client: {exc}"
            logger.error(error)
            result["errors"].append(error)
            return result

    try:
        query = "ExecutionStatus='Running'"
        if workflow_type:
            query += f" AND WorkflowType='{workflow_type}'"

        workflows = [workflow async for workflow in client.list_workflows(query=query)]
        result["workflows_found"] = len(workflows)

        if not workflows:
            logger.info("No running workflows found for broadcast.")
            return result

        signals_sent = 0
        for workflow_info in workflows:
            try:
                handle = client.get_workflow_handle(workflow_info.id)
                await handle.signal(signal_name, payload)
                signals_sent += 1
            except Exception as exc:  # noqa: BLE001
                error = f"Failed to signal workflow {workflow_info.id}: {exc}"
                logger.warning(error)
                result["errors"].append(error)

        result["signals_sent"] = signals_sent
        logger.info(
            "Event broadcast complete (%s/%s signals delivered)",
            signals_sent,
            len(workflows),
        )
        return result
    except Exception as exc:  # noqa: BLE001
        error = f"Failed during workflow broadcast: {exc}"
        logger.error(error)
        result["errors"].append(error)
        return result


__all__ = [
    "persist_event",
    "emit_event",
    "broadcast_event",
]
