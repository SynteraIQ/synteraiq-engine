from __future__ import annotations

import importlib
from typing import Generator

import pytest

from flow.events.registry import event_registry


@pytest.fixture(autouse=True)
def reset_registry() -> Generator[None, None, None]:
    """Ensure registry contains only core events for each test."""
    import flow.events.core_events as core_events

    event_registry.reset()
    importlib.reload(core_events)
    yield
    event_registry.reset()
    importlib.reload(core_events)


def test_proposal_submitted_metadata_includes_context() -> None:
    metadata = event_registry.get_event_metadata("proposal.submitted")
    assert metadata.tenant_scoped is True
    assert metadata.requires_correlation_id is True
    assert "tenant_id" in metadata.required_context_keys
    assert "correlation_id" in metadata.required_context_keys
    assert "proposal" in metadata.tags


def test_approval_completed_requires_context_validation() -> None:
    event_cls = event_registry.get_event_class("approval.completed")
    valid_context = {"tenant_id": "tenant-1", "correlation_id": "corr-1"}
    assert event_cls.validate_context(valid_context) is None

    invalid_context = {"tenant_id": "tenant-1"}
    error_message = event_cls.validate_context(invalid_context)
    assert error_message is not None
    assert "correlation_id" in error_message

