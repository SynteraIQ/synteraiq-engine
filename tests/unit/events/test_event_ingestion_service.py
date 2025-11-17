from __future__ import annotations

from datetime import datetime, timezone
import asyncio
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from unittest.mock import AsyncMock, Mock

from core_platform.services.workflow.execution.event_ingestion_service import (
    WorkflowEventIngestionService,
)
from core_platform.entities.workflow.workflow_event import WorkflowEvent
from flow.events.registry import event_registry


@pytest.fixture(autouse=True)
def reset_registry() -> None:
    import importlib
    import flow.events.core_events as core_events

    event_registry.reset()
    importlib.reload(core_events)
    yield
    event_registry.reset()
    importlib.reload(core_events)


@pytest.fixture
def mock_session() -> AsyncSession:
    session = AsyncMock(spec=AsyncSession)
    session.flush = AsyncMock()
    session.add = Mock()
    session.execute = AsyncMock()
    return session


def test_enqueue_event_persists_event(mock_session: AsyncSession) -> None:
    service = WorkflowEventIngestionService(mock_session)
    fake_event = WorkflowEvent(
        event_name="proposal.submitted",
        event_version="1.0.0",
        event_type="external",
        category="finance",
        status="pending",
        priority=0,
        payload={"proposal_id": "prop-123"},
        context={"tenant_id": "tenant-1"},
        available_at=datetime.now(timezone.utc),
    )
    service.repository = AsyncMock()
    service.repository.create_event = AsyncMock(return_value=fake_event)

    event_cls = event_registry.get_event_class("proposal.submitted")
    envelope = event_cls.build_envelope(
        {"proposal_id": "prop-123", "account_id": "tenant-1", "submitted_by": "user-1"},
        {"tenant_id": "tenant-1", "correlation_id": "corr-1"},
    )
    metadata = event_registry.get_event_metadata("proposal.submitted")

    async def _run():
        return await service.enqueue_event(
            envelope=envelope,
            metadata=metadata,
            priority=3,
            source="unit-test",
            target_workflow_id="workflow-xyz",
            target_workflow_type="definition",
        )

    result = asyncio.run(_run())

    service.repository.create_event.assert_awaited_once()
    kwargs: dict[str, Any] = service.repository.create_event.await_args.kwargs
    assert kwargs["event_name"] == "proposal.submitted"
    assert kwargs["priority"] == 3
    assert kwargs["source"] == "unit-test"
    assert kwargs["target_workflow_id"] == "workflow-xyz"
    assert kwargs["tenant_id"] == "tenant-1"
    assert kwargs["metadata_snapshot"]["event_type"] == metadata.event_type.value
    assert kwargs["metadata_snapshot"]["category"] == metadata.category.value
    assert result is fake_event

