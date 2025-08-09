"""
Unit tests for Temporal workflow persistence activities.

Tests idempotent activities with in-memory database for workflow and step tracking.
"""

import pytest
import pytest_asyncio
import asyncio
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core_platform.entities.core import Base
from core_platform.entities.core.workflow_types import (
    WorkflowRun, StepRun, Workflow,
    WorkflowRunStatus, StepRunStatus
)
from flow.temporal.activities.workflow_persistence import (
    record_workflow_started,
    record_step_started,
    record_step_completed,
    record_workflow_completed,
    check_sla_violations,
    ExtendedStepStatus,
    ExtendedWorkflowStatus,
    _map_to_core_step_status,
    _map_to_core_workflow_status
)


@pytest_asyncio.fixture
async def async_session():
    """Create an in-memory SQLite database for testing."""
    # Create async engine with in-memory SQLite
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False
    )
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Create session
    async_session_maker = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session_maker() as session:
        yield session
        await session.rollback()
    
    # Clean up
    await engine.dispose()


@pytest_asyncio.fixture
async def sample_workflow_run(async_session):
    """Create a sample workflow run for testing."""
    workflow_id = uuid4()
    workflow_run_id = uuid4()
    
    # Create workflow
    workflow = Workflow(
        id=workflow_id,
        name="Test Workflow",
        description="Test workflow for unit tests",
        version="1.0.0",
        steps=[
            {"id": "step1", "name": "Step 1", "timeout_seconds": 3600},
            {"id": "step2", "name": "Step 2", "timeout_seconds": 7200},
            {"id": "step3", "name": "Step 3"}
        ],
        groups=[],
        flow=[],
        created_by=uuid4(),
        tenant_id=uuid4(),
        is_active=True
    )
    
    # Create workflow run with snapshot
    workflow_run = WorkflowRun(
        id=workflow_run_id,
        workflow_id=workflow_id,
        definition_snapshot={
            "name": "Test Workflow",
            "steps": [
                {"id": "step1", "name": "Step 1", "timeout_seconds": 3600},
                {"id": "step2", "name": "Step 2", "timeout_seconds": 7200},
                {"id": "step3", "name": "Step 3"}
            ]
        },
        target_entity_type="TestEntity",
        target_entity_id=uuid4(),
        status=WorkflowRunStatus.PENDING,
        context={"test": "context"},
        timeout_at=datetime.now(timezone.utc) + timedelta(hours=24)
    )
    
    async_session.add(workflow)
    async_session.add(workflow_run)
    await async_session.commit()
    
    return workflow_run


class TestWorkflowPersistenceActivities:
    """Test suite for workflow persistence activities."""
    
    @pytest.mark.asyncio
    async def test_record_workflow_started(self, async_session, sample_workflow_run, monkeypatch):
        """Test recording workflow start."""
        # Mock the session getter
        async def mock_get_session():
            yield async_session
        
        monkeypatch.setattr(
            "flow.temporal.activities.workflow_persistence.get_async_session",
            mock_get_session
        )
        
        # Test activity
        result = await record_workflow_started({
            "workflow_run_id": str(sample_workflow_run.id)
        })
        
        assert result["success"] is True
        assert result["workflow_run_id"] == str(sample_workflow_run.id)
        
        # Verify database update
        stmt = select(WorkflowRun).where(WorkflowRun.id == sample_workflow_run.id)
        db_result = await async_session.execute(stmt)
        updated_run = db_result.scalar_one()
        
        assert updated_run.status == WorkflowRunStatus.RUNNING
        assert updated_run.started_at is not None
    
    @pytest.mark.asyncio
    async def test_record_step_started_with_sla(self, async_session, sample_workflow_run, monkeypatch):
        """Test recording step start with SLA tracking."""
        async def mock_get_session():
            yield async_session
        
        monkeypatch.setattr(
            "flow.temporal.activities.workflow_persistence.get_async_session",
            mock_get_session
        )
        
        # Start step with timeout from snapshot
        result = await record_step_started({
            "workflow_run_id": str(sample_workflow_run.id),
            "step_id": "step1",
            "assigned_to": ["user1", "user2"]
        })
        
        assert result["success"] is True
        assert result["step_id"] == "step1"
        assert result["due_at"] is not None  # Should have SLA from snapshot
        
        # Verify database
        stmt = select(StepRun).where(
            (StepRun.workflow_run_id == sample_workflow_run.id) &
            (StepRun.step_id == "step1")
        )
        db_result = await async_session.execute(stmt)
        step_run = db_result.scalar_one()
        
        assert step_run.status == StepRunStatus.IN_PROGRESS
        assert step_run.started_at is not None
        assert step_run.due_at is not None
        assert step_run.assigned_to == ["user1", "user2"]
    
    @pytest.mark.asyncio
    async def test_record_step_started_idempotent(self, async_session, sample_workflow_run, monkeypatch):
        """Test that record_step_started is idempotent."""
        async def mock_get_session():
            yield async_session
        
        monkeypatch.setattr(
            "flow.temporal.activities.workflow_persistence.get_async_session",
            mock_get_session
        )
        
        # Start step twice
        first_result = await record_step_started({
            "workflow_run_id": str(sample_workflow_run.id),
            "step_id": "step1",
            "assigned_to": ["user1"]
        })
        
        second_result = await record_step_started({
            "workflow_run_id": str(sample_workflow_run.id),
            "step_id": "step1",
            "assigned_to": ["user2", "user3"]  # Different assignees
        })
        
        assert first_result["success"] is True
        assert second_result["success"] is True
        
        # Should only have one record, updated
        stmt = select(StepRun).where(
            (StepRun.workflow_run_id == sample_workflow_run.id) &
            (StepRun.step_id == "step1")
        )
        db_result = await async_session.execute(stmt)
        step_runs = db_result.scalars().all()
        
        assert len(step_runs) == 1
        assert step_runs[0].assigned_to == ["user2", "user3"]  # Updated
    
    @pytest.mark.asyncio
    async def test_record_step_completed_with_approval(self, async_session, sample_workflow_run, monkeypatch):
        """Test recording step completion with approval status."""
        async def mock_get_session():
            yield async_session
        
        monkeypatch.setattr(
            "flow.temporal.activities.workflow_persistence.get_async_session",
            mock_get_session
        )
        
        # First start the step
        await record_step_started({
            "workflow_run_id": str(sample_workflow_run.id),
            "step_id": "step1"
        })
        
        # Complete with approval
        result = await record_step_completed({
            "workflow_run_id": str(sample_workflow_run.id),
            "step_id": "step1",
            "status": ExtendedStepStatus.APPROVED,
            "outputs": {"approved_by": "manager"},
            "approvals_received": ["manager"],
            "comments": "Looks good, approved"
        })
        
        assert result["success"] is True
        assert result["status"] == ExtendedStepStatus.APPROVED
        
        # Verify database
        stmt = select(StepRun).where(
            (StepRun.workflow_run_id == sample_workflow_run.id) &
            (StepRun.step_id == "step1")
        )
        db_result = await async_session.execute(stmt)
        step_run = db_result.scalar_one()
        
        assert step_run.status == StepRunStatus.COMPLETED  # Mapped from APPROVED
        assert step_run.completed_at is not None
        assert step_run.approvals_received == ["manager"]
        assert step_run.meta_data["extended_status"] == ExtendedStepStatus.APPROVED
        assert step_run.meta_data["comments"] == "Looks good, approved"
    
    @pytest.mark.asyncio
    async def test_record_step_completed_with_meeting_request(self, async_session, sample_workflow_run, monkeypatch):
        """Test recording step with meeting request status."""
        async def mock_get_session():
            yield async_session
        
        monkeypatch.setattr(
            "flow.temporal.activities.workflow_persistence.get_async_session",
            mock_get_session
        )
        
        # Start and then request meeting
        await record_step_started({
            "workflow_run_id": str(sample_workflow_run.id),
            "step_id": "step2"
        })
        
        result = await record_step_completed({
            "workflow_run_id": str(sample_workflow_run.id),
            "step_id": "step2",
            "status": ExtendedStepStatus.MEETING_REQUESTED,
            "outputs": {"meeting_date": "2024-01-20"},
            "comments": "Need to discuss budget implications"
        })
        
        assert result["success"] is True
        
        # Verify status is still in progress
        stmt = select(StepRun).where(
            (StepRun.workflow_run_id == sample_workflow_run.id) &
            (StepRun.step_id == "step2")
        )
        db_result = await async_session.execute(stmt)
        step_run = db_result.scalar_one()
        
        assert step_run.status == StepRunStatus.IN_PROGRESS  # Still in progress
        assert step_run.meta_data["extended_status"] == ExtendedStepStatus.MEETING_REQUESTED
    
    @pytest.mark.asyncio
    async def test_record_workflow_completed_with_sla_check(self, async_session, sample_workflow_run, monkeypatch):
        """Test recording workflow completion with SLA violation check."""
        async def mock_get_session():
            yield async_session
        
        monkeypatch.setattr(
            "flow.temporal.activities.workflow_persistence.get_async_session",
            mock_get_session
        )
        
        # Start workflow
        await record_workflow_started({
            "workflow_run_id": str(sample_workflow_run.id)
        })
        
        # Complete workflow after timeout (SLA violation)
        completed_at = sample_workflow_run.timeout_at + timedelta(hours=1)
        
        result = await record_workflow_completed({
            "workflow_run_id": str(sample_workflow_run.id),
            "status": ExtendedWorkflowStatus.APPROVED,
            "outputs": {"final_amount": 50000},
            "completed_at": completed_at
        })
        
        assert result["success"] is True
        assert result["sla_violated"] is True
        
        # Verify database
        stmt = select(WorkflowRun).where(WorkflowRun.id == sample_workflow_run.id)
        db_result = await async_session.execute(stmt)
        updated_run = db_result.scalar_one()
        
        assert updated_run.status == WorkflowRunStatus.APPROVED
        assert updated_run.completed_at is not None
        assert updated_run.meta_data["sla_violated"] is True
    
    @pytest.mark.asyncio
    async def test_check_sla_violations(self, async_session, monkeypatch):
        """Test SLA violation checking."""
        async def mock_get_session():
            yield async_session
        
        monkeypatch.setattr(
            "flow.temporal.activities.workflow_persistence.get_async_session",
            mock_get_session
        )
        
        # Create overdue workflow
        overdue_workflow = WorkflowRun(
            id=uuid4(),
            workflow_id=uuid4(),
            definition_snapshot={},
            target_entity_type="TestEntity",
            target_entity_id=uuid4(),
            status=WorkflowRunStatus.RUNNING,
            timeout_at=datetime.now(timezone.utc) - timedelta(hours=2)  # Overdue
        )
        
        # Create overdue step
        overdue_step = StepRun(
            id=uuid4(),
            workflow_run_id=overdue_workflow.id,
            step_id="overdue_step",
            status=StepRunStatus.IN_PROGRESS,
            due_at=datetime.now(timezone.utc) - timedelta(hours=1)  # Overdue
        )
        
        async_session.add(overdue_workflow)
        async_session.add(overdue_step)
        await async_session.commit()
        
        # Check violations
        result = await check_sla_violations({"check_all": True})
        
        assert result["success"] is True
        assert len(result["overdue_workflows"]) == 1
        assert len(result["overdue_steps"]) == 1
        assert result["overdue_workflows"][0]["workflow_run_id"] == str(overdue_workflow.id)
        assert result["overdue_steps"][0]["step_id"] == "overdue_step"


class TestStatusMapping:
    """Test status mapping functions."""
    
    def test_map_step_status_to_core(self):
        """Test mapping extended step status to core status."""
        # Approval statuses map to completed
        assert _map_to_core_step_status(ExtendedStepStatus.APPROVED) == StepRunStatus.COMPLETED
        assert _map_to_core_step_status(ExtendedStepStatus.REJECTED) == StepRunStatus.COMPLETED
        assert _map_to_core_step_status(ExtendedStepStatus.AUTO_APPROVED) == StepRunStatus.COMPLETED
        
        # Special statuses remain in progress
        assert _map_to_core_step_status(ExtendedStepStatus.MEETING_REQUESTED) == StepRunStatus.IN_PROGRESS
        assert _map_to_core_step_status(ExtendedStepStatus.ON_HOLD) == StepRunStatus.IN_PROGRESS
        assert _map_to_core_step_status(ExtendedStepStatus.ESCALATED) == StepRunStatus.IN_PROGRESS
        
        # Timeout maps to failed
        assert _map_to_core_step_status(ExtendedStepStatus.TIMED_OUT) == StepRunStatus.FAILED
    
    def test_map_workflow_status_to_core(self):
        """Test mapping extended workflow status to core status."""
        # Direct mappings
        assert _map_to_core_workflow_status(ExtendedWorkflowStatus.APPROVED) == WorkflowRunStatus.APPROVED
        assert _map_to_core_workflow_status(ExtendedWorkflowStatus.REJECTED) == WorkflowRunStatus.REJECTED
        assert _map_to_core_workflow_status(ExtendedWorkflowStatus.TIMED_OUT) == WorkflowRunStatus.TIMEOUT
        
        # Special statuses
        assert _map_to_core_workflow_status(ExtendedWorkflowStatus.ON_HOLD) == WorkflowRunStatus.PAUSED
        assert _map_to_core_workflow_status(ExtendedWorkflowStatus.AWAITING_MEETING) == WorkflowRunStatus.RUNNING
        assert _map_to_core_workflow_status(ExtendedWorkflowStatus.PARTIALLY_APPROVED) == WorkflowRunStatus.RUNNING


if __name__ == "__main__":
    pytest.main([__file__, "-v"])