from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Awaitable, Dict, List, Tuple
from uuid import UUID, uuid4

from core_platform.entities.workflow.workflow_event import WorkflowEvent, WorkflowEventStatus
from flow.events.dispatcher import DispatcherConfig, EventDispatcher
from flow.events.handlers import event_handler, handler_registry


class StubRepository:
    """In-memory repository test double."""

    def __init__(self) -> None:
        self.completed: List[UUID] = []
        self.failed: List[Tuple[UUID, str]] = []
        self.pending: List[WorkflowEvent] = []
        self.recovery_events: List[WorkflowEvent] = []
        self.heartbeat_calls: List[UUID] = []

    async def fetch_pending(self, *, limit: int) -> List[WorkflowEvent]:
        return self.pending[:limit]

    async def mark_processing(self, event_id: UUID, worker_id: str) -> WorkflowEvent | None:
        for event in self.pending:
            if event.id == event_id:
                event.status = WorkflowEventStatus.PROCESSING.value
                return event
        return None

    async def mark_completed(self, event_id: UUID) -> None:
        self.completed.append(event_id)
        self.pending = [event for event in self.pending if event.id != event_id]

    async def mark_failed(self, event_id: UUID, error_message: str, *, max_retries: int | None = None) -> None:
        self.failed.append((event_id, error_message))
        self.pending = [event for event in self.pending if event.id != event_id]

    async def recover_stuck_events(self, cutoff: datetime) -> List[WorkflowEvent]:
        events = list(self.recovery_events)
        self.recovery_events.clear()
        return events

    async def heartbeat(self, event_id: UUID, worker_id: str) -> None:
        self.heartbeat_calls.append(event_id)


def make_event(**overrides: Any) -> WorkflowEvent:
    defaults: Dict[str, Any] = {
        "id": uuid4(),
        "event_name": "proposal.submitted",
        "event_version": "1.0.0",
        "event_type": "external",
        "category": "finance",
        "status": WorkflowEventStatus.PENDING.value,
        "priority": 0,
        "payload": {
            "proposal_id": "proposal-1",
            "account_id": "tenant-1",
            "submitted_by": "user-1",
        },
        "context": {"tenant_id": "tenant-1", "correlation_id": "corr-1"},
        "available_at": datetime.now(timezone.utc),
    }
    defaults.update(overrides)
    return WorkflowEvent(**defaults)


def run_async(coro: Awaitable[Any]) -> Any:
    return asyncio.run(coro)


def reset_handlers() -> None:
    handler_registry.reset()


def test_dispatcher_processes_event_successfully() -> None:
    reset_handlers()

    processed: List[UUID] = []

    @event_handler("proposal.submitted", priority=1, max_concurrency=2)
    async def handle(event: WorkflowEvent, envelope):
        processed.append(event.id)

    repo = StubRepository()

    @asynccontextmanager
    async def repo_provider():
        yield repo

    dispatcher = EventDispatcher(
        repository_provider=repo_provider,
        config=DispatcherConfig(worker_count=2, enable_poller=False),
    )

    event = make_event()

    async def scenario():
        await dispatcher.start()
        await dispatcher.enqueue_event(event)
        await asyncio.sleep(0.05)
        await dispatcher.stop()

    run_async(scenario())

    assert processed == [event.id]
    assert repo.completed == [event.id]
    assert repo.failed == []


def test_dispatcher_enforces_handler_concurrency() -> None:
    reset_handlers()

    active = 0
    max_active = 0

    @event_handler("proposal.submitted", max_concurrency=1)
    async def handle(event: WorkflowEvent, envelope):
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.05)
        active -= 1

    repo = StubRepository()

    @asynccontextmanager
    async def repo_provider():
        yield repo

    dispatcher = EventDispatcher(
        repository_provider=repo_provider,
        config=DispatcherConfig(worker_count=3, enable_poller=False),
    )

    events = [make_event(id=uuid4()) for _ in range(3)]

    async def scenario():
        await dispatcher.start()
        for evt in events:
            await dispatcher.enqueue_event(evt)
        await asyncio.sleep(0.3)
        await dispatcher.stop()

    run_async(scenario())

    assert max_active == 1
    assert repo.failed == []
    assert sorted(repo.completed) == sorted(evt.id for evt in events)


def test_dispatcher_marks_event_failed_on_exception() -> None:
    reset_handlers()

    @event_handler("proposal.submitted")
    async def handle(event: WorkflowEvent, envelope):
        raise RuntimeError("boom")

    repo = StubRepository()

    @asynccontextmanager
    async def repo_provider():
        yield repo

    dispatcher = EventDispatcher(
        repository_provider=repo_provider,
        config=DispatcherConfig(worker_count=1, enable_poller=False),
    )

    event = make_event()

    async def scenario():
        await dispatcher.start()
        await dispatcher.enqueue_event(event)
        await asyncio.sleep(0.05)
        await dispatcher.stop()

    run_async(scenario())

    assert repo.completed == []
    assert repo.failed and repo.failed[0][0] == event.id


def test_dispatcher_recovers_stale_events() -> None:
    reset_handlers()

    processed: List[UUID] = []

    @event_handler("proposal.submitted")
    async def handle(event: WorkflowEvent, envelope):
        processed.append(event.id)

    repo = StubRepository()
    stale_event = make_event()
    repo.recovery_events = [stale_event]

    @asynccontextmanager
    async def repo_provider():
        yield repo

    dispatcher = EventDispatcher(
        repository_provider=repo_provider,
        config=DispatcherConfig(worker_count=1, enable_poller=False),
    )

    async def scenario():
        await dispatcher.start()
        await asyncio.sleep(0.05)
        await dispatcher.stop()

    run_async(scenario())

    assert processed == [stale_event.id]
    assert stale_event.id in repo.completed


def test_dispatcher_sends_heartbeat_for_long_handler() -> None:
    reset_handlers()

    repo = StubRepository()

    @event_handler("proposal.submitted", max_concurrency=1)
    async def handle(event: WorkflowEvent, envelope):
        await asyncio.sleep(0.05)

    @asynccontextmanager
    async def repo_provider():
        yield repo

    dispatcher = EventDispatcher(
        repository_provider=repo_provider,
        config=DispatcherConfig(
            worker_count=1,
            enable_poller=False,
            heartbeat_interval_seconds=0.01,
        ),
    )

    event = make_event()

    async def scenario():
        await dispatcher.start()
        await dispatcher.enqueue_event(event)
        await asyncio.sleep(0.1)
        await dispatcher.stop()

    run_async(scenario())

    assert event.id in repo.heartbeat_calls
