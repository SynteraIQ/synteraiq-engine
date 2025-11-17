from __future__ import annotations

import asyncio
import importlib
from contextlib import asynccontextmanager
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Dict, Iterator, List
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core_platform.entities.workflow.workflow_event import WorkflowEvent, WorkflowEventStatus
from core_platform.entities.workflow.workflow_event_dlq import WorkflowEventDLQ
from core_platform.repositories.workflow.event import WorkflowEventRepository
from flow.events.base import EventContext, EventEnvelope
from flow.events.dispatcher import DispatcherConfig, EventDispatcher
from flow.events.handlers import event_handler, handler_registry
from flow.events.registry import event_registry

from tests.conftest import TEST_DATABASE_URL


@pytest.fixture(scope="session", autouse=True)
def apply_migrations() -> Iterator[None]:
    """
    Apply Alembic migrations against the test database for the e2e scenario.
    """
    config = Config(str(Path(__file__).resolve().parents[3] / "alembic.ini"))
    sync_url = TEST_DATABASE_URL.replace("+asyncpg", "")
    config.set_main_option("sqlalchemy.url", sync_url)
    previous_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = sync_url
    try:
        command.upgrade(config, "head")
    except Exception as exc:  # pragma: no cover - environment specific
        if previous_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous_db_url
        pytest.skip(
            f"PostgreSQL test database unavailable: {exc}",
            allow_module_level=True,
        )
    try:
        yield
    finally:
        if previous_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous_db_url


@pytest.mark.asyncio
async def test_capex_event_flow_end_to_end(test_engine) -> None:
    """
    Emit a `proposal.submitted` event and verify persistence, dispatch, and handling.
    """
    import flow.events.core_events as core_events  # Ensure canonical events loaded

    importlib.reload(core_events)
    handler_registry.reset()

    async_session_factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    processed_events: List[Dict[str, object]] = []

    @event_handler("proposal.submitted", priority=10, max_concurrency=1, timeout_seconds=5.0)
    async def proposal_handler(event: WorkflowEvent, envelope: EventEnvelope) -> None:
        processed_events.append(
            {
                "event_id": event.id,
                "payload": envelope.payload.copy(),
                "context": envelope.context.model_dump(),
            }
        )
        await asyncio.sleep(0)

    payload = {
        "proposal_id": "prop-e2e-001",
        "account_id": "tenant-e2e",
        "submitted_by": "user-e2e",
    }
    context = EventContext(
        tenant_id="tenant-e2e",
        correlation_id=str(uuid4()),
        causation_id=str(uuid4()),
        triggered_by="e2e-test-suite",
        trace_id=str(uuid4()),
    )
    event_cls = event_registry.get_event_class("proposal.submitted")
    envelope = event_cls.build_envelope(payload, context)
    metadata = event_registry.get_event_metadata("proposal.submitted")

    async with async_session_factory() as session:
        repo = WorkflowEventRepository(session)
        context_dict = envelope.context.model_dump()
        metadata_snapshot = _serialize_metadata(metadata)
        workflow_event = await repo.create_event(
            event_name=envelope.event_name,
            event_version=envelope.version,
            event_type=metadata.event_type.value,
            category=metadata.category.value,
            signal_name=metadata.signal_name,
            status=WorkflowEventStatus.PENDING.value,
            priority=0,
            source="tests.e2e.capex",
            tenant_id=context_dict.get("tenant_id"),
            workspace_id=context_dict.get("workspace_id"),
            correlation_id=context_dict.get("correlation_id"),
            causation_id=context_dict.get("causation_id"),
            trace_id=context_dict.get("trace_id"),
            triggered_by=context_dict.get("triggered_by"),
            target_workflow_id=None,
            target_workflow_type=metadata.target_workflow_type,
            available_at=datetime.now(timezone.utc),
            payload=envelope.payload,
            context=context_dict,
            metadata_snapshot=metadata_snapshot,
        )
        await session.commit()

    @asynccontextmanager
    async def repository_provider() -> AsyncIterator[WorkflowEventRepository]:
        async with async_session_factory() as session:
            repo = WorkflowEventRepository(session)
            try:
                yield repo
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    dispatcher = EventDispatcher(
        repository_provider=repository_provider,
        config=DispatcherConfig(
            worker_count=1,
            queue_size=16,
            enable_poller=True,
            poll_interval_seconds=0.05,
            heartbeat_interval_seconds=0.0,
            dlq_poll_interval_seconds=0.05,
        ),
    )

    try:
        await dispatcher.start()
        await _wait_for_event_completion(
            async_session_factory,
            workflow_event.id,
            timeout_seconds=5.0,
        )
    finally:
        await dispatcher.stop()
        handler_registry.reset()
        importlib.reload(core_events)

    assert processed_events, "Expected proposal handler to process the emitted event."
    assert processed_events[0]["payload"]["proposal_id"] == payload["proposal_id"]

    async with async_session_factory() as session:
        db_event = await session.get(WorkflowEvent, workflow_event.id)
        assert db_event is not None
        assert db_event.status == WorkflowEventStatus.COMPLETED.value
        assert db_event.retry_count == 0
        assert db_event.correlation_id == context.correlation_id
        dlq_count = await session.scalar(
            select(func.count())
            .select_from(WorkflowEventDLQ)
            .where(WorkflowEventDLQ.event_id == db_event.id)
        )
        assert dlq_count == 0
        await session.delete(db_event)
        await session.commit()


async def _wait_for_event_completion(
    session_factory: async_sessionmaker[AsyncSession],
    event_id: UUID,
    *,
    timeout_seconds: float,
) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_seconds
    while asyncio.get_event_loop().time() < deadline:
        async with session_factory() as session:
            repo = WorkflowEventRepository(session)
            event = await repo.get_by_id(event_id)
            if event and event.status == WorkflowEventStatus.COMPLETED.value:
                return
        await asyncio.sleep(0.05)
    raise AssertionError("Workflow event did not complete within expected time window.")


def _serialize_metadata(metadata) -> Dict[str, object]:
    return {
        "description": metadata.description,
        "event_type": metadata.event_type.value,
        "category": metadata.category.value,
        "version": metadata.version,
        "signal_name": metadata.signal_name,
        "tags": sorted(metadata.tags),
        "requires_correlation_id": metadata.requires_correlation_id,
        "requires_trace_id": metadata.requires_trace_id,
        "required_context_keys": sorted(metadata.required_context_keys),
        "optional_context_keys": sorted(metadata.optional_context_keys),
    }



