"""Unit tests for prior-step stakeholder recipient collection and FYI copy."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core_platform.services.workflow.approval_outcome_notification import (
    build_stakeholder_decision_subject_and_message,
    build_stakeholder_release_subject_and_message,
    build_stakeholder_timeout_subject_and_message,
    collect_prior_stakeholder_user_ids,
)


def _ar(
    step_id: str,
    seq: int,
    *,
    decided_by: UUID | None = None,
    assigned_to: list[str] | None = None,
):
    return SimpleNamespace(
        step_id=step_id,
        sequence_number=seq,
        decided_by=decided_by,
        assigned_to=assigned_to or [],
    )


@pytest.mark.asyncio
async def test_collect_prior_stakeholders_sequence_filter():
    session = MagicMock()
    wr = uuid4()
    u_a = uuid4()
    u_b = uuid4()
    u_c = uuid4()
    chain = [
        _ar("step1", 1, decided_by=u_a, assigned_to=[str(u_a), "role-cfo"]),
        _ar("step2", 2, decided_by=u_b, assigned_to=[]),
        _ar("step3", 3, decided_by=u_c, assigned_to=[str(u_c)]),
    ]
    with patch("core_platform.repositories.workflow.ApprovalRequestRepository") as MockRepo:
        MockRepo.return_value.get_approval_chain = AsyncMock(return_value=chain)
        out = await collect_prior_stakeholder_user_ids(session, wr, "step3")
    assert out == [u_a, u_b]


@pytest.mark.asyncio
async def test_collect_prior_stakeholders_excludes_submitter():
    session = MagicMock()
    wr = uuid4()
    submitter = uuid4()
    u_other = uuid4()
    # Current step is step2; prior is step1 (u_other). Excluding submitter must not drop u_other.
    chain = [
        _ar("step1", 1, decided_by=u_other, assigned_to=[]),
        _ar("step2", 2, decided_by=submitter, assigned_to=[]),
    ]
    with patch("core_platform.repositories.workflow.ApprovalRequestRepository") as MockRepo:
        MockRepo.return_value.get_approval_chain = AsyncMock(return_value=chain)
        out = await collect_prior_stakeholder_user_ids(
            session, wr, "step2", exclude_user_id=submitter
        )
    assert out == [u_other]


@pytest.mark.asyncio
async def test_collect_prior_stakeholders_dedupes_decided_by_and_assigned():
    session = MagicMock()
    wr = uuid4()
    u1 = uuid4()
    chain = [
        _ar("step1", 1, decided_by=u1, assigned_to=[str(u1)]),
        _ar("step2", 2, decided_by=uuid4(), assigned_to=[]),
    ]
    with patch("core_platform.repositories.workflow.ApprovalRequestRepository") as MockRepo:
        MockRepo.return_value.get_approval_chain = AsyncMock(return_value=chain)
        out = await collect_prior_stakeholder_user_ids(session, wr, "step2")
    assert out == [u1]


@pytest.mark.asyncio
async def test_collect_prior_stakeholders_missing_step_returns_empty():
    session = MagicMock()
    wr = uuid4()
    chain = [_ar("step1", 1, decided_by=uuid4())]
    with patch("core_platform.repositories.workflow.ApprovalRequestRepository") as MockRepo:
        MockRepo.return_value.get_approval_chain = AsyncMock(return_value=chain)
        out = await collect_prior_stakeholder_user_ids(session, wr, "unknown_step")
    assert out == []


def test_build_stakeholder_decision_approved():
    subj, msg = build_stakeholder_decision_subject_and_message(
        "approved",
        "P-001 Widget",
        "cfo_approval",
        "user@ref",
        "ok",
    )
    assert "P-001 Widget" in subj
    assert "approved" in subj.lower()
    assert "Your proposal" not in msg
    assert "cfo_approval" in msg


def test_build_stakeholder_timeout_neutral():
    subj, msg = build_stakeholder_timeout_subject_and_message(
        "P-002",
        "CapExProposal",
        "legal_review",
    )
    assert "timed out" in subj.lower()
    assert "Your " not in msg
    assert "legal_review" in msg


def test_build_stakeholder_release_neutral():
    subj, msg = build_stakeholder_release_subject_and_message("P-003")
    assert "released from hold" in subj.lower()
    assert "Your proposal" not in msg
