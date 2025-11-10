"""
Async dispatcher for durable workflow events.

Responsible for:
- Loading pending events from persistence
- Enqueuing events into a bounded asyncio queue
- Executing registered handlers with per-handler concurrency limits
- Marking events completed or failed in persistence
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import AsyncContextManager, Any, Callable, Dict, List, Optional, Set, cast
from uuid import UUID, uuid4

from core_platform.entities.workflow.workflow_event import WorkflowEvent
from core_platform.repositories.workflow.event import WorkflowEventRepository
from flow.events.base import EventContext, EventEnvelope
from flow.events.handlers import HandlerDefinition, handler_registry

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class DispatcherConfig:
    """Runtime configuration for the event dispatcher."""

    queue_size: int = 512
    worker_count: int = 4
    poll_interval_seconds: float = 0.5
    poll_batch_size: int = 50
    enable_poller: bool = True
    worker_shutdown_timeout: float = 5.0
    recovery_stale_after_seconds: float = 60.0
    heartbeat_interval_seconds: float = 10.0


RepositoryProvider = Callable[[], AsyncContextManager[WorkflowEventRepository]]


class EventDispatcher:
    """
    Async runtime that executes registered handlers for persisted workflow events.
    """

    def __init__(
        self,
        repository_provider: RepositoryProvider,
        *,
        config: Optional[DispatcherConfig] = None,
    ) -> None:
        self._repository_provider = repository_provider
        self._config = config or DispatcherConfig()
        self._queue: asyncio.Queue[WorkflowEvent | object] = asyncio.Queue(
            maxsize=self._config.queue_size
        )
        self._stop_sentinel: object = object()
        self._worker_tasks: List[asyncio.Task[None]] = []
        self._poller_task: Optional[asyncio.Task[None]] = None
        self._stopped: bool = True
        self._dispatcher_id: str = f"dispatcher-{uuid4()}"
        self._inflight_event_ids: Set[UUID] = set()
        self._handler_semaphores: Dict[str, asyncio.Semaphore] = {}

    async def start(self) -> None:
        if not self._stopped:
            logger.warning("EventDispatcher already running.")
            return

        logger.info(
            "Starting EventDispatcher with %s workers (queue size=%s)",
            self._config.worker_count,
            self._config.queue_size,
        )
        self._stopped = False
        await self._recover_stale_events()

        for index in range(self._config.worker_count):
            task = asyncio.create_task(self._worker_loop(worker_index=index))
            self._worker_tasks.append(task)

        if self._config.enable_poller:
            self._poller_task = asyncio.create_task(self._poller_loop())

    async def stop(self) -> None:
        if self._stopped:
            return

        logger.info("Stopping EventDispatcher.")
        self._stopped = True

        if self._poller_task:
            self._poller_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._poller_task
            self._poller_task = None

        # Signal workers to exit
        for _ in self._worker_tasks:
            await self._queue.put(self._stop_sentinel)

        await asyncio.gather(*self._worker_tasks, return_exceptions=True)
        self._worker_tasks.clear()
        logger.info("EventDispatcher stopped.")

    async def enqueue_event(self, event: WorkflowEvent) -> None:
        """
        Enqueue an already-persisted event for processing.
        """
        if event.id in self._inflight_event_ids:
            logger.debug("Event %s already inflight; skipping enqueue.", event.id)
            return
        self._inflight_event_ids.add(event.id)
        await self._queue.put(event)

    async def _worker_loop(self, *, worker_index: int) -> None:
        worker_name = f"worker-{worker_index}"
        try:
            while True:
                item = await self._queue.get()
                try:
                    if item is self._stop_sentinel:
                        return
                    if not isinstance(item, WorkflowEvent):
                        logger.warning("Received non-event item on queue: %r", item)
                        continue
                    event = item
                    await self._process_event(event, worker_name=worker_name)
                finally:
                    self._queue.task_done()
        except asyncio.CancelledError:
            logger.debug("%s cancelled.", worker_name)
            raise
        except Exception as exc:
            logger.exception("Unhandled error in %s: %s", worker_name, exc)

    async def _poller_loop(self) -> None:
        """
        Poll for pending events and enqueue them.
        """
        logger.info("EventDispatcher poller started.")
        try:
            while not self._stopped:
                async with self._repository_provider() as repo:
                    events = await repo.fetch_pending(
                        limit=self._config.poll_batch_size
                    )

                    for event in events:
                        if event.id in self._inflight_event_ids:
                            continue
                        claimed = await repo.mark_processing(event.id, self._dispatcher_id)
                        if claimed:
                            await self.enqueue_event(claimed)

                await asyncio.sleep(self._config.poll_interval_seconds)
        except asyncio.CancelledError:
            logger.debug("EventDispatcher poller cancelled.")
        except Exception as exc:
            logger.exception("Poller loop encountered error: %s", exc)
        finally:
            logger.info("EventDispatcher poller stopped.")

    async def _process_event(self, event: WorkflowEvent, *, worker_name: str) -> None:
        event_name = cast(str, event.event_name)
        handler_definitions = handler_registry.get(event_name)
        envelope = self._build_envelope(event)
        log_extra = {
            "event_id": str(event.id),
            "event_name": event_name,
            "tenant_id": getattr(event, "tenant_id", None),
            "correlation_id": getattr(event, "correlation_id", None),
        }

        if not handler_definitions:
            logger.info(
                "No handlers registered for event '%s'. Marking completed.",
                event_name,
                extra=log_extra,
            )
            await self._mark_completed(event)
            self._inflight_event_ids.discard(event.id)
            return

        logger.debug(
            "%s processing event %s (%s handlers).",
            worker_name,
            event.id,
            len(handler_definitions),
            extra=log_extra,
        )

        try:
            handler_tasks = [
                asyncio.create_task(
                    self._execute_handler(definition, event, envelope)
                )
                for definition in handler_definitions
            ]
            await asyncio.gather(*handler_tasks)
        except Exception as exc:
            logger.exception(
                "Event %s failed during handler execution: %s", event.id, exc
            )
            await self._mark_failed(event, str(exc))
        else:
            logger.info("Event %s processed successfully.", event.id, extra=log_extra)
            await self._mark_completed(event)
        finally:
            self._inflight_event_ids.discard(event.id)

    async def _execute_handler(
        self,
        definition: HandlerDefinition,
        event: WorkflowEvent,
        envelope: EventEnvelope,
    ) -> None:
        semaphore = self._get_semaphore(definition)
        async with semaphore:
            stop_event = asyncio.Event()
            heartbeat_task: Optional[asyncio.Task[None]] = None
            if self._config.heartbeat_interval_seconds > 0:
                heartbeat_task = asyncio.create_task(
                    self._heartbeat(event.id, stop_event),
                    name=f"heartbeat-{event.id}",
                )

            handler_coro = definition.func(event, envelope)
            try:
                if definition.timeout_seconds:
                    await asyncio.wait_for(handler_coro, timeout=definition.timeout_seconds)
                else:
                    await handler_coro
            finally:
                stop_event.set()
                if heartbeat_task is not None:
                    heartbeat_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await heartbeat_task
    async def _mark_completed(self, event: WorkflowEvent) -> None:
        async with self._repository_provider() as repo:
            await repo.mark_completed(event.id)
        logger.debug("Event %s marked completed.", event.id)

    async def _mark_failed(self, event: WorkflowEvent, error_message: str) -> None:
        async with self._repository_provider() as repo:
            await repo.mark_failed(event.id, error_message)
        logger.debug("Event %s marked failed.", event.id)

    def _get_semaphore(self, definition: HandlerDefinition) -> asyncio.Semaphore:
        key = f"{definition.event_name}:{definition.name}"
        semaphore = self._handler_semaphores.get(key)
        if semaphore is None:
            semaphore = asyncio.Semaphore(definition.max_concurrency)
            self._handler_semaphores[key] = semaphore
        return semaphore

    @staticmethod
    def _build_envelope(event: WorkflowEvent) -> EventEnvelope:
        payload = cast(Dict[str, Any], event.payload or {})
        context_dict: Dict[str, Any] = {}
        if isinstance(event.context, dict):
            context_dict = cast(Dict[str, Any], event.context)
        if not isinstance(context_dict, dict):
            context_dict = {}
        context = EventContext(**context_dict)
        return EventEnvelope(
            event_name=cast(str, event.event_name),
            version=cast(str, event.event_version),
            payload=payload,
            context=context,
        )

    @property
    def config(self) -> DispatcherConfig:
        return self._config

    @property
    def dispatcher_id(self) -> str:
        return self._dispatcher_id

    async def _recover_stale_events(self) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(
            seconds=self._config.recovery_stale_after_seconds
        )
        async with self._repository_provider() as repo:
            recovered = await repo.recover_stuck_events(cutoff)
        if not recovered:
            return
        for event in recovered:
            await self.enqueue_event(event)
        logger.warning("Recovered %s workflow events stuck in processing.", len(recovered))

    async def _heartbeat(self, event_id: UUID, stop_event: asyncio.Event) -> None:
        interval = self._config.heartbeat_interval_seconds
        if interval <= 0:
            return
        try:
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=interval)
                except asyncio.TimeoutError:
                    async with self._repository_provider() as repo:
                        await repo.heartbeat(event_id, self._dispatcher_id)
        except asyncio.CancelledError:
            raise