from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Awaitable, Dict, List, Tuple
from uuid import UUID, uuid4

from core_platform.entities.workflow.workflow_event import WorkflowEvent, WorkflowEventStatus
from flow.events.dispatcher import DispatcherConfig, EventDispatcher
from flow.events.handlers import event_handler, handler_registry


@dataclass
class StubDLQEntry:
    id: UUID
    event_id: UUID
    handler_name: str
    retry_count: int = 0
    max_retries: int = 5
    next_attempt_at: datetime | None = None
    last_error: str = ""


class StubRepository:
    """In-memory repository test double."""

    def __init__(self) -> None:
        self.completed: List[UUID] = []
        self.failed: List[Tuple[UUID, str]] = []
        self.pending: List[WorkflowEvent] = []
        self.recovery_events: List[WorkflowEvent] = []
        self.heartbeat_calls: List[UUID] = []
        self.events: Dict[UUID, WorkflowEvent] = {}
        self.dlq_entries: Dict[Tuple[UUID, str], StubDLQEntry] = {}
        self.claim_batches: List[List[StubDLQEntry]] = []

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
        event = self.events.get(event_id)
        if event:
            event.status = WorkflowEventStatus.COMPLETED.value

    async def mark_failed(self, event_id: UUID, error_message: str, *, max_retries: int | None = None) -> None:
        self.failed.append((event_id, error_message))
        self.pending = [event for event in self.pending if event.id != event_id]
        event = self.events.get(event_id)
        if event:
            event.status = WorkflowEventStatus.FAILED.value

    async def recover_stuck_events(self, cutoff: datetime) -> List[WorkflowEvent]:
        events = list(self.recovery_events)
        self.recovery_events.clear()
        return events

    async def heartbeat(self, event_id: UUID, worker_id: str) -> None:
        self.heartbeat_calls.append(event_id)

    async def reset_to_pending(self, event_id: UUID, *, available_at: datetime | None = None) -> WorkflowEvent | None:
        event = self.events.get(event_id)
        if event is None:
            return None
        event.status = WorkflowEventStatus.PENDING.value
        if available_at:
            event.available_at = available_at
        if event not in self.pending:
            self.pending.append(event)
        return event

    async def record_dlq_failure(
        self,
        *,
        event: WorkflowEvent,
        handler_name: str,
        error_message: str,
        base_delay_seconds: float,
        backoff_multiplier: float,
        max_delay_seconds: float,
        max_retries: int,
    ) -> StubDLQEntry:
        key = (event.id, handler_name)
        entry = self.dlq_entries.get(key)
        now = datetime.now(timezone.utc)
        if entry is None:
            entry = StubDLQEntry(
                id=uuid4(),
                event_id=event.id,
                handler_name=handler_name,
                retry_count=1,
                max_retries=max_retries,
                next_attempt_at=now,
                last_error=error_message,
            )
            self.dlq_entries[key] = entry
        else:
            entry.retry_count = min(entry.retry_count + 1, max_retries)
            entry.last_error = error_message
            entry.next_attempt_at = now
        self.claim_batches.append([entry])
        return entry

    async def claim_dlq_entries(self, *, now: datetime, limit: int, worker_id: str) -> List[StubDLQEntry]:
        if not self.claim_batches:
            return []
        batch = self.claim_batches.pop(0)
        return batch[:limit]

    async def mark_dlq_entry_rescheduled(
        self,
        entry_id: UUID,
        *,
        next_attempt_at: datetime | None,
        retry_count: int | None = None,
        last_error: str | None = None,
    ) -> StubDLQEntry | None:
        for entry in self.dlq_entries.values():
            if entry.id == entry_id:
                entry.next_attempt_at = next_attempt_at
                if retry_count is not None:
                    entry.retry_count = retry_count
                if last_error is not None:
                    entry.last_error = last_error
                return entry
        return None

    async def delete_dlq_entry(self, entry_id: UUID) -> None:
        to_delete = None
        for key, entry in self.dlq_entries.items():
            if entry.id == entry_id:
                to_delete = key
                break
        if to_delete:
            self.dlq_entries.pop(to_delete)

    async def delete_dlq_entries_for_event(self, event_id: UUID) -> None:
        keys = [key for key in self.dlq_entries if key[0] == event_id]
        for key in keys:
            self.dlq_entries.pop(key)

    async def force_replay_dlq_entry(self, entry_id: UUID) -> StubDLQEntry | None:
        for entry in self.dlq_entries.values():
            if entry.id == entry_id:
                entry.next_attempt_at = datetime.now(timezone.utc)
                return entry
        return None

    async def force_replay_dlq_event(self, event_id: UUID) -> int:
        count = 0
        now = datetime.now(timezone.utc)
        for entry in self.dlq_entries.values():
            if entry.event_id == event_id:
                entry.next_attempt_at = now
                count += 1
        return count

    async def list_dlq_entries(
        self,
        *,
        limit: int = 100,
        tenant_id: str | None = None,
        event_name: str | None = None,
    ) -> List[StubDLQEntry]:
        entries = list(self.dlq_entries.values())
        results: List[StubDLQEntry] = []
        for entry in entries:
            if tenant_id:
                event = self.events.get(entry.event_id)
                if event and event.tenant_id != tenant_id:
                    continue
            if event_name:
                event = self.events.get(entry.event_id)
                if event and event.event_name != event_name:
                    continue
            results.append(entry)
            if len(results) >= limit:
                break
        return results

    async def get_by_id(self, event_id: UUID) -> WorkflowEvent | None:
        return self.events.get(event_id)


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
    repo.events[event.id] = event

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
    for evt in events:
        repo.events[evt.id] = evt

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
    repo.events[event.id] = event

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
    repo.events[stale_event.id] = stale_event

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
    repo.events[event.id] = event

    async def scenario():
        await dispatcher.start()
        await dispatcher.enqueue_event(event)
        await asyncio.sleep(0.1)
        await dispatcher.stop()

    run_async(scenario())

    assert event.id in repo.heartbeat_calls


def test_dispatcher_records_dlq_on_handler_failure() -> None:
    reset_handlers()

    @event_handler("proposal.submitted")
    async def handle(event: WorkflowEvent, envelope):
        raise RuntimeError("explode")  # noqa: TRY003

    repo = StubRepository()

    @asynccontextmanager
    async def repo_provider():
        yield repo

    dispatcher = EventDispatcher(
        repository_provider=repo_provider,
        config=DispatcherConfig(worker_count=1, enable_poller=False),
    )

    event = make_event()
    repo.events[event.id] = event

    async def scenario():
        await dispatcher.start()
        await dispatcher.enqueue_event(event)
        await asyncio.sleep(0.05)
        await dispatcher.stop()

    run_async(scenario())

    assert repo.failed and repo.failed[0][0] == event.id
    assert (event.id, "handle") in repo.dlq_entries


def test_dispatcher_replays_dlq_entries() -> None:
    reset_handlers()

    processed: List[UUID] = []

    @event_handler("proposal.submitted")
    async def handle(event: WorkflowEvent, envelope):
        processed.append(event.id)

    repo = StubRepository()

    @asynccontextmanager
    async def repo_provider():
        yield repo

    dispatcher = EventDispatcher(
        repository_provider=repo_provider,
        config=DispatcherConfig(
            worker_count=1,
            enable_poller=False,
            dlq_poll_interval_seconds=0.01,
        ),
    )

    event = make_event()
    repo.events[event.id] = event
    event.status = WorkflowEventStatus.FAILED.value

    entry = StubDLQEntry(
        id=uuid4(),
        event_id=event.id,
        handler_name="handle",
        retry_count=1,
        max_retries=5,
        next_attempt_at=datetime.now(timezone.utc),
        last_error="boom",
    )
    repo.dlq_entries[(event.id, "handle")] = entry
    repo.claim_batches.append([entry])

    async def scenario():
        await dispatcher.start()
        await asyncio.sleep(0.1)
        await dispatcher.stop()

    run_async(scenario())

    assert processed == [event.id]
    assert (event.id, "handle") not in repo.dlq_entries
