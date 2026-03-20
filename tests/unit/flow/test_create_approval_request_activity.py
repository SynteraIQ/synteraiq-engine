"""Unit tests for create_approval_request_activity (mocked DB)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


@pytest.mark.asyncio
async def test_create_approval_request_rejects_empty_assigned_to() -> None:
    from flow.temporal.activities.approval_persistence import create_approval_request_activity

    result = await create_approval_request_activity(
        {
            "workflow_run_id": str(uuid4()),
            "step_id": "approval-step-1",
            "assigned_to": [],
            "account_id": str(uuid4()),
        }
    )
    assert result["success"] is False
    assert result.get("error") == "assigned_to_required"


@pytest.mark.asyncio
async def test_create_approval_request_idempotent_existing_row() -> None:
    from flow.temporal.activities import approval_persistence as mod

    existing_id = uuid4()
    existing = MagicMock()
    existing.id = existing_id

    session_obj = MagicMock()
    cm = AsyncMock()
    cm.__aenter__.return_value = session_obj
    cm.__aexit__.return_value = None

    repo = AsyncMock()
    repo.get_by_workflow_run_and_step = AsyncMock(return_value=existing)

    with patch.object(mod, "AsyncSessionLocal", return_value=cm):
        with patch.object(mod, "ApprovalRequestRepository", return_value=repo):
            result = await mod.create_approval_request_activity(
                {
                    "workflow_run_id": str(uuid4()),
                    "step_id": "step-a",
                    "assigned_to": [str(uuid4())],
                    "account_id": str(uuid4()),
                }
            )

    assert result["success"] is True
    assert result["approval_request_id"] == str(existing_id)
    assert result.get("already_exists") is True
    repo.create_approval_request.assert_not_called()


@pytest.mark.asyncio
async def test_create_approval_request_inserts_new_row() -> None:
    from flow.temporal.activities import approval_persistence as mod

    new_id = uuid4()
    created = MagicMock()
    created.id = new_id

    session_obj = MagicMock()
    session_obj.commit = AsyncMock()
    cm = AsyncMock()
    cm.__aenter__.return_value = session_obj
    cm.__aexit__.return_value = None

    repo = AsyncMock()
    repo.get_by_workflow_run_and_step = AsyncMock(return_value=None)
    repo.get_approval_chain = AsyncMock(return_value=[MagicMock(), MagicMock()])
    repo.create_approval_request = AsyncMock(return_value=created)

    approver = str(uuid4())
    wf = str(uuid4())
    acc = str(uuid4())

    with patch.object(mod, "AsyncSessionLocal", return_value=cm):
        with patch.object(mod, "ApprovalRequestRepository", return_value=repo):
            result = await mod.create_approval_request_activity(
                {
                    "workflow_run_id": wf,
                    "step_id": "step-b",
                    "assigned_to": [approver],
                    "account_id": acc,
                    "workspace_id": None,
                    "title": "Approval Required: capex_proposal",
                    "description": "Please review",
                    "timeout_hours": 24,
                    "priority": "high",
                    "entity_type": "capex_proposal",
                    "entity_id": str(uuid4()),
                    "submitter_id": str(uuid4()),
                }
            )

    assert result["success"] is True
    assert result["approval_request_id"] == str(new_id)
    assert result.get("already_exists") is False
    repo.create_approval_request.assert_awaited_once()
    call_kw = repo.create_approval_request.await_args.kwargs
    assert call_kw["step_id"] == "step-b"
    assert call_kw["assigned_to"] == [approver]
    assert call_kw["sequence_number"] == 3  # len(chain) + 1
