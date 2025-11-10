from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Dict
from uuid import uuid4

import pytest
import asyncio

from flow.events import emitter
from flow.events.registry import event_registry


@pytest.fixture(autouse=True)
def reset_registry() -> None:
    """Ensure canonical events are registered for each test."""
    import importlib
    import flow.events.core_events as core_events

    event_registry.reset()
    importlib.reload(core_events)
    yield
    event_registry.reset()
    importlib.reload(core_events)


class DummyService:
    """Test double for WorkflowEventIngestionService."""

    def __init__(self, session: Any):
        self.session = session
        self.kwargs: Dict[str, Any] = {}
        self.event = SimpleNamespace(
            id=uuid4(),
            event_name="proposal.submitted",
            event_version="1.0.0",
            priority=0,
            available_at=datetime.now(timezone.utc),
        )

    async def enqueue_event(self, **kwargs: Any):
        self.kwargs = kwargs
        return self.event


@asynccontextmanager
async def dummy_session_ctx():
    yield SimpleNamespace()


def test_persist_event_uses_ingestion_service(monkeypatch: pytest.MonkeyPatch) -> None:
    dummy_service = DummyService(session=None)

    monkeypatch.setattr(
        emitter,
        "WorkflowEventIngestionService",
        lambda session: dummy_service,
    )
    monkeypatch.setattr(emitter, "get_async_session_context", dummy_session_ctx)

    async def _run():
        return await emitter.persist_event(
            event_name="proposal.submitted",
            payload={
                "proposal_id": "prop-123",
                "account_id": "tenant-1",
                "submitted_by": "user-99",
            },
            context={"tenant_id": "tenant-1", "correlation_id": "corr-123"},
            priority=5,
            source="test-suite",
            target_workflow_id="workflow-abc",
            target_workflow_type="definition",
        )

    event = asyncio.run(_run())

    assert event.id == dummy_service.event.id
    assert dummy_service.kwargs["priority"] == 5
    assert dummy_service.kwargs["source"] == "test-suite"
    assert dummy_service.kwargs["target_workflow_id"] == "workflow-abc"


def test_emit_event_returns_event_id(monkeypatch: pytest.MonkeyPatch) -> None:
    dummy_service = DummyService(session=None)

    monkeypatch.setattr(
        emitter,
        "WorkflowEventIngestionService",
        lambda session: dummy_service,
    )
    monkeypatch.setattr(emitter, "get_async_session_context", dummy_session_ctx)

    async def _run():
        return await emitter.emit_event(
            "proposal.submitted",
            {
                "proposal_id": "prop-999",
                "account_id": "tenant-55",
                "submitted_by": "user-1",
            },
            context={"tenant_id": "tenant-55", "correlation_id": "corr-9"},
            priority=2,
        )

    event_id = asyncio.run(_run())

    assert event_id == dummy_service.event.id

