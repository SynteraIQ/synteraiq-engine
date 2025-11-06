"""
Integration tests for Temporal workflow integration.

Tests transaction safety, idempotency, and failure scenarios.
"""

import pytest
import asyncio
from uuid import uuid4, UUID
from datetime import datetime, timezone
from unittest.mock import patch, AsyncMock, MagicMock

from core_platform.entities.finance.capex import CapExProposal
from core_platform.entities.workflow import WorkflowRun, StepRun
from core_platform.services.finance.capex.workflow import WorkflowSubmissionService
from core_platform.exceptions.business import BusinessException


class TestTemporalTransactionSafety:
    """Test transaction boundaries and fail-fast behavior."""

    @pytest.mark.asyncio
    async def test_temporal_unavailable_prevents_db_writes(
        self, async_session, test_proposal, test_user
    ):
        """
        Test that Temporal unavailability prevents any DB writes.

        Critical: This verifies Fix #1 (Transaction Boundary Safety).

        Expected behavior:
        1. Temporal validation fails
        2. BusinessException raised
        3. No workflow_run created
        4. No step_runs created
        5. Proposal remains in 'draft' status
        6. Transaction rolled back
        """
        # Arrange
        from core_platform.services.finance.capex.workflow import CapExWorkflowResolutionService

        resolution_service = CapExWorkflowResolutionService(async_session)
        submission_service = WorkflowSubmissionService(
            async_session,
            workflow_resolution_service=resolution_service
        )

        # Mock Temporal to be unavailable
        with patch('flow.temporal.client.get_temporal_client', side_effect=RuntimeError("Temporal server unavailable")):
            # Act & Assert
            with pytest.raises(BusinessException) as exc_info:
                await submission_service.submit_proposal(
                    proposal_id=test_proposal.id,
                    account_id=test_proposal.account_id,
                    workspace_id=test_proposal.workspace_id,
                    submitted_by=test_user.id,
                    notes="Test submission"
                )

            # Verify error message
            assert "unavailable" in str(exc_info.value).lower()

        # Verify: No workflow_run created
        from core_platform.repositories.workflow import WorkflowRunRepository
        workflow_run_repo = WorkflowRunRepository(async_session)

        stmt = select(WorkflowRun).where(WorkflowRun.entity_id == test_proposal.id)
        result = await async_session.execute(stmt)
        workflow_runs = result.scalars().all()

        assert len(workflow_runs) == 0, "No workflow_run should be created"

        # Verify: No step_runs created
        from core_platform.repositories.workflow import StepRunRepository
        step_run_repo = StepRunRepository(async_session)

        stmt = select(StepRun).join(WorkflowRun).where(WorkflowRun.entity_id == test_proposal.id)
        result = await async_session.execute(stmt)
        step_runs = result.scalars().all()

        assert len(step_runs) == 0, "No step_runs should be created"

        # Verify: Proposal status unchanged
        await async_session.refresh(test_proposal)
        assert test_proposal.status == 'draft', "Proposal should remain in draft"
        assert test_proposal.is_locked == False, "Proposal should not be locked"
        assert test_proposal.workflow_run_id is None, "No workflow_run_id should be set"

    @pytest.mark.asyncio
    async def test_temporal_failure_after_validation_rolls_back(
        self, async_session, test_proposal, test_user
    ):
        """
        Test that Temporal failure after validation still rolls back DB changes.

        This tests the edge case where validation passes but start_workflow fails.
        """
        # Arrange
        from core_platform.services.finance.capex.workflow import CapExWorkflowResolutionService

        resolution_service = CapExWorkflowResolutionService(async_session)
        submission_service = WorkflowSubmissionService(
            async_session,
            workflow_resolution_service=resolution_service
        )

        # Mock: Validation passes, but workflow start fails
        with patch('flow.temporal.client.get_temporal_client') as mock_get_client:
            # Validation succeeds (returns client)
            mock_client = AsyncMock()
            mock_get_client.return_value = mock_client

            # But start_workflow fails
            mock_client.start_workflow = AsyncMock(
                side_effect=RuntimeError("Workflow start failed")
            )

            # Act & Assert
            with pytest.raises(BusinessException):
                await submission_service.submit_proposal(
                    proposal_id=test_proposal.id,
                    account_id=test_proposal.account_id,
                    workspace_id=test_proposal.workspace_id,
                    submitted_by=test_user.id,
                    notes="Test submission"
                )

        # Verify: Transaction rolled back (no orphaned records)
        from sqlalchemy import select

        stmt = select(WorkflowRun).where(WorkflowRun.entity_id == test_proposal.id)
        result = await async_session.execute(stmt)
        workflow_runs = result.scalars().all()

        assert len(workflow_runs) == 0, "Transaction should be rolled back"

        # Verify: Proposal unchanged
        await async_session.refresh(test_proposal)
        assert test_proposal.status == 'draft'
        assert not test_proposal.is_locked

    @pytest.mark.asyncio
    async def test_successful_submission_creates_all_records(
        self, async_session, test_proposal, test_user, mock_temporal_client
    ):
        """
        Test that successful Temporal start creates all expected DB records.

        This is the happy path test.
        """
        # Arrange
        from core_platform.services.finance.capex.workflow import CapExWorkflowResolutionService

        resolution_service = CapExWorkflowResolutionService(async_session)
        submission_service = WorkflowSubmissionService(
            async_session,
            workflow_resolution_service=resolution_service
        )

        # Mock Temporal to succeed
        with patch('flow.temporal.client.get_temporal_client', return_value=mock_temporal_client):
            # Act
            result = await submission_service.submit_proposal(
                proposal_id=test_proposal.id,
                account_id=test_proposal.account_id,
                workspace_id=test_proposal.workspace_id,
                submitted_by=test_user.id,
                notes="Test submission"
            )

        # Assert: Submission succeeded
        assert result.success == True
        assert result.data is not None

        # Verify: WorkflowRun created
        from sqlalchemy import select

        stmt = select(WorkflowRun).where(WorkflowRun.entity_id == test_proposal.id)
        result_db = await async_session.execute(stmt)
        workflow_run = result_db.scalar_one()

        assert workflow_run is not None
        assert workflow_run.status == 'running'
        assert workflow_run.temporal_workflow_id is not None

        # Verify: StepRuns created
        stmt = select(StepRun).where(StepRun.workflow_run_id == workflow_run.id)
        result_db = await async_session.execute(stmt)
        step_runs = result_db.scalars().all()

        assert len(step_runs) > 0, "Should create step runs"

        # Verify: Proposal updated
        await async_session.refresh(test_proposal)
        assert test_proposal.status == 'pending_approval'
        assert test_proposal.is_locked == True
        assert test_proposal.workflow_run_id == workflow_run.id


class TestTemporalActivityIdempotency:
    """Test activity idempotency and retry handling."""

    @pytest.mark.asyncio
    async def test_record_workflow_started_idempotent(
        self, async_session, test_workflow_run
    ):
        """
        Test that record_workflow_started is idempotent.

        Critical: This verifies Fix #2 (Activity Idempotency).

        Expected behavior:
        1. First call: Updates started_at
        2. Second call: Returns success without update
        3. started_at timestamp unchanged
        """
        # Arrange
        from flow.temporal.activities.workflow_persistence import record_workflow_started

        original_started_at = datetime(2025, 1, 1, 10, 0, 0)
        test_workflow_run.started_at = original_started_at
        async_session.add(test_workflow_run)
        await async_session.commit()

        # Act: Call activity again (simulating retry)
        params = {
            "workflow_run_id": str(test_workflow_run.id),
            "started_at": datetime(2025, 1, 1, 12, 0, 0).isoformat()  # Different time
        }

        result = await record_workflow_started(params)

        # Assert: Returns success
        assert result["success"] == True
        assert result.get("idempotent") == True

        # Verify: started_at NOT updated (idempotent)
        await async_session.refresh(test_workflow_run)
        assert test_workflow_run.started_at == original_started_at, \
            "started_at should not change on retry"

    @pytest.mark.asyncio
    async def test_record_step_completed_idempotent(
        self, async_session, test_workflow_run, test_step_run
    ):
        """
        Test that record_step_completed is idempotent.

        Expected behavior:
        1. First call: Updates completed_at
        2. Second call: Returns success without update
        3. completed_at timestamp unchanged
        """
        # Arrange
        from flow.temporal.activities.workflow_persistence import record_step_completed

        original_completed_at = datetime(2025, 1, 1, 11, 0, 0)
        test_step_run.completed_at = original_completed_at
        test_step_run.status = 'completed'
        async_session.add(test_step_run)
        await async_session.commit()

        # Act: Call activity again (simulating retry)
        params = {
            "workflow_run_id": str(test_workflow_run.id),
            "step_id": test_step_run.step_definition_id,
            "status": "completed",
            "completed_at": datetime(2025, 1, 1, 13, 0, 0).isoformat()  # Different time
        }

        result = await record_step_completed(params)

        # Assert: Returns success
        assert result["success"] == True
        assert result.get("idempotent") == True

        # Verify: completed_at NOT updated (idempotent)
        await async_session.refresh(test_step_run)
        assert test_step_run.completed_at == original_completed_at, \
            "completed_at should not change on retry"

    @pytest.mark.asyncio
    async def test_record_workflow_completed_idempotent(
        self, async_session, test_workflow_run
    ):
        """
        Test that record_workflow_completed is idempotent.

        Expected behavior:
        1. First call: Updates completed_at
        2. Second call: Returns success without update
        3. completed_at timestamp unchanged
        """
        # Arrange
        from flow.temporal.activities.workflow_persistence import record_workflow_completed

        original_completed_at = datetime(2025, 1, 1, 12, 0, 0)
        test_workflow_run.completed_at = original_completed_at
        test_workflow_run.status = 'completed'
        async_session.add(test_workflow_run)
        await async_session.commit()

        # Act: Call activity again (simulating retry)
        params = {
            "workflow_run_id": str(test_workflow_run.id),
            "status": "completed",
            "completed_at": datetime(2025, 1, 1, 14, 0, 0).isoformat()  # Different time
        }

        result = await record_workflow_completed(params)

        # Assert: Returns success
        assert result["success"] == True
        assert result.get("idempotent") == True

        # Verify: completed_at NOT updated (idempotent)
        await async_session.refresh(test_workflow_run)
        assert test_workflow_run.completed_at == original_completed_at, \
            "completed_at should not change on retry"

    @pytest.mark.asyncio
    async def test_multiple_retries_no_duplicates(
        self, async_session, test_workflow_run
    ):
        """
        Test that multiple activity retries don't create duplicate records.

        Simulates network issues causing multiple retries.
        """
        # Arrange
        from flow.temporal.activities.workflow_persistence import (
            record_workflow_started,
            record_step_completed
        )

        # Act: Retry workflow_started multiple times
        params = {
            "workflow_run_id": str(test_workflow_run.id),
            "started_at": datetime(2025, 1, 1, 10, 0, 0).isoformat()
        }

        results = []
        for i in range(5):  # Simulate 5 retries
            result = await record_workflow_started(params)
            results.append(result)

        # Assert: All calls succeeded
        assert all(r["success"] for r in results)

        # Assert: First call updated, rest were idempotent
        assert results[0].get("idempotent") != True  # First call
        assert all(r.get("idempotent") == True for r in results[1:])  # Rest idempotent

        # Verify: Only one workflow_run record
        from sqlalchemy import select, func

        stmt = select(func.count()).select_from(WorkflowRun).where(
            WorkflowRun.id == test_workflow_run.id
        )
        result_db = await async_session.execute(stmt)
        count = result_db.scalar()

        assert count == 1, "Should only have one workflow_run record"


class TestTemporalEndToEnd:
    """End-to-end tests for complete workflow execution."""

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_complete_workflow_flow(
        self, async_session, test_proposal, test_user, mock_temporal_client
    ):
        """
        Test complete flow: submit → approve → complete.

        This is a comprehensive E2E test.
        """
        # Arrange
        from core_platform.services.finance.capex.workflow import (
            WorkflowSubmissionService,
            CapExWorkflowResolutionService
        )
        from core_platform.services.workflow.execution import WorkflowStepOrchestrationService

        resolution_service = CapExWorkflowResolutionService(async_session)
        submission_service = WorkflowSubmissionService(
            async_session,
            workflow_resolution_service=resolution_service
        )
        orchestration_service = WorkflowStepOrchestrationService(async_session)

        # Step 1: Submit proposal
        with patch('flow.temporal.client.get_temporal_client', return_value=mock_temporal_client):
            result = await submission_service.submit_proposal(
                proposal_id=test_proposal.id,
                account_id=test_proposal.account_id,
                workspace_id=test_proposal.workspace_id,
                submitted_by=test_user.id
            )

        assert result.success == True
        workflow_run_id = result.data["workflow_run_id"]

        # Step 2: Get first approval step
        from sqlalchemy import select
        from core_platform.entities.workflow import StepRun

        stmt = select(StepRun).where(
            StepRun.workflow_run_id == workflow_run_id,
            StepRun.step_type == 'approval',
            StepRun.status == 'pending'
        ).order_by(StepRun.sequence)

        result_db = await async_session.execute(stmt)
        approval_step = result_db.scalar_one_or_none()

        assert approval_step is not None, "Should have approval step"

        # Step 3: Approve step
        result = await orchestration_service.approve_step(
            workflow_run_id=workflow_run_id,
            step_id=approval_step.step_definition_id,
            user_id=test_user.id,
            comment="Approved via E2E test"
        )

        assert result.success == True

        # Step 4: Verify step updated
        await async_session.refresh(approval_step)
        assert approval_step.status in ['approved', 'completed']

        # Step 5: Verify proposal status
        await async_session.refresh(test_proposal)
        # Status depends on if this was the final step
        assert test_proposal.status in ['pending_approval', 'approved']


# Fixtures

@pytest.fixture
def test_proposal(async_session):
    """Create a test proposal."""
    from core_platform.entities.finance.capex import CapExProposal

    proposal = CapExProposal(
        id=uuid4(),
        proposal_no="TEST-2025-001",
        name="Test Proposal",
        amount=100,  # 100 Lacs
        currency="Lacs",
        category="budgeted",
        priority="medium",
        status="draft",
        account_id=uuid4(),
        workspace_id=uuid4(),
        created_by=uuid4()
    )

    async_session.add(proposal)
    await async_session.commit()

    return proposal


@pytest.fixture
def test_user():
    """Create a test user."""
    from core_platform.entities.core import User

    return User(
        id=uuid4(),
        email="test@example.com",
        first_name="Test",
        last_name="User"
    )


@pytest.fixture
def test_workflow_run(async_session):
    """Create a test workflow run."""
    workflow_run = WorkflowRun(
        id=uuid4(),
        workflow_definition_id=uuid4(),
        entity_type="capex_proposal",
        entity_id=uuid4(),
        run_number="WF-TEST-001",
        status="running",
        account_id=uuid4(),
        workspace_id=uuid4(),
        started_by=uuid4(),
        context={}
    )

    async_session.add(workflow_run)
    await async_session.commit()

    return workflow_run


@pytest.fixture
def test_step_run(async_session, test_workflow_run):
    """Create a test step run."""
    step_run = StepRun(
        id=uuid4(),
        workflow_run_id=test_workflow_run.id,
        step_definition_id="test_step_1",
        step_name="Test Step",
        step_type="approval",
        status="pending",
        sequence=1,
        account_id=test_workflow_run.account_id,
        workspace_id=test_workflow_run.workspace_id,
        context={},
        created_by=test_workflow_run.started_by
    )

    async_session.add(step_run)
    await async_session.commit()

    return step_run


@pytest.fixture
def mock_temporal_client():
    """Create a mock Temporal client."""
    mock_client = AsyncMock()

    # Mock workflow handle
    mock_handle = MagicMock()
    mock_handle.id = "test-workflow-id"

    # Mock start_workflow to return handle
    mock_client.start_workflow = AsyncMock(return_value=mock_handle)

    return mock_client

