from __future__ import annotations

import importlib
import json
from typing import Generator

import pytest
from typer.testing import CliRunner

from flow.events.cli import app
from flow.events.registry import event_registry

runner = CliRunner()


@pytest.fixture(autouse=True)
def reset_registry() -> Generator[None, None, None]:
    """Ensure core events are registered for each CLI test."""
    import flow.events.core_events as core_events

    event_registry.reset()
    importlib.reload(core_events)
    yield
    event_registry.reset()
    importlib.reload(core_events)


def test_list_outputs_registered_event() -> None:
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert "proposal.submitted" in result.stdout


def test_show_outputs_metadata_json() -> None:
    result = runner.invoke(app, ["show", "proposal.submitted", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["name"] == "proposal.submitted"
    assert data["category"] == "finance"
    assert "tenant_id" in data["required_context_keys"]


def test_emit_dry_run_validates_payload() -> None:
    payload = {
        "proposal_id": "prop-123",
        "account_id": "tenant-1",
        "submitted_by": "user-99",
    }

    result = runner.invoke(
        app,
        [
            "emit",
            "proposal.submitted",
            "-p",
            json.dumps(payload),
            "--tenant-id",
            "tenant-1",
            "--correlation-id",
            "corr-123",
        ],
    )

    assert result.exit_code == 0
    envelope = json.loads(result.stdout)
    assert envelope["event_name"] == "proposal.submitted"
    assert envelope["payload"]["proposal_id"] == "prop-123"


def test_emit_execute_persists_event(monkeypatch: pytest.MonkeyPatch) -> None:
    from uuid import uuid4

    event_id = uuid4()

    async def fake_emit(*args, **kwargs):
        return event_id

    monkeypatch.setattr("flow.events.emitter.emit_event", fake_emit)

    payload = {
        "proposal_id": "prop-200",
        "account_id": "tenant-9",
        "submitted_by": "user-200",
    }

    result = runner.invoke(
        app,
        [
            "emit",
            "proposal.submitted",
            "--execute",
            "-p",
            json.dumps(payload),
            "--tenant-id",
            "tenant-9",
            "--correlation-id",
            "corr-200",
        ],
    )

    assert result.exit_code == 0
    assert str(event_id) in result.stdout

