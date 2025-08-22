# tests/integration/test_capex_e2e.py
"""
End-to-end acceptance tests for CapEx approval workflow.
"""

import pytest
import pytest_asyncio
from typing import Dict, Any, Optional
from uuid import UUID, uuid4
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from core_platform.entities.core import BaseEntity
from core_platform.entities.capex_proposal import CapexProposal, ProposalStatus
from core_platform.entities.core.workflow_types import WorkflowRun, StepRun, WorkflowRunStatus, StepRunStatus
from core_platform.repositories.capex_repository import CapexRepository
from core_platform.repositories.workflow_repository import WorkflowRepository
from assistants.finance.capex.services.workflow_builder import CapexWorkflowBuilder
from api.schemas.capex_schemas import CreateProposalRequest


# Test constants
TEST_ACCOUNT_ID = uuid4()
TEST_USER_ID = uuid4()
TEST_WORKSPACE_ID = uuid4()


@pytest_asyncio.fixture
async def async_session():
    """Create async session with in-memory SQLite."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(BaseEntity.metadata.create_all)
    
    async_session_maker = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session_maker() as session:
        yield session
    
    await engine.dispose()


@pytest_asyncio.fixture
async def mock_temporal_client():
    """Mock Temporal client."""
    client = AsyncMock()
    client.start_workflow = AsyncMock(return_value=Mock(id="test-workflow-id"))
    client.get_workflow_handle = AsyncMock()
    return client


@pytest_asyncio.fixture
async def capex_repo(async_session):
    """Create CapEx repository."""
    return CapexRepository(async_session)


@pytest_asyncio.fixture
async def workflow_repo(async_session):
    """Create workflow repository."""
    return WorkflowRepository(async_session)


class TestCapExAutoApproval:
    """Test automatic approval for amounts below threshold."""
    
    async def test_submit_auto_approve(
        self,
        capex_repo: CapexRepository,
        workflow_repo: WorkflowRepository,
        mock_temporal_client
    ):
        """Test: amount ≤ threshold → finance auto-approves → no CFO → run APPROVED."""
        
        # Create proposal below auto-threshold
        proposal = await capex_repo.create_proposal(
            account_id=TEST_ACCOUNT_ID,
            workspace_id=TEST_WORKSPACE_ID,
            title="Small Equipment Purchase",
            description="Purchase of office equipment",
            amount=Decimal("5000"),  # Below 10000 threshold
            currency="USD",
            department="IT",
            requested_by=TEST_USER_ID
        )
        
        # Build workflow with auto-approval threshold
        builder = CapexWorkflowBuilder()
        account_settings = {
            'auto_threshold': 10000,
            'enterprise_threshold': 100000
        }
        
        workflow_def = builder.build_from_proposal(proposal, account_settings)
        definition_snapshot = builder.to_dict(workflow_def)
        
        # Verify finance step has auto-approve
        finance_step = definition_snapshot['step_groups'][0]['steps'][0]
        assert finance_step['id'] == 'finance_approval'
        assert finance_step['inputs']['auto_approve'] is True
        
        # Create workflow run
        context = {
            "proposal_id": str(proposal.id),
            "amount": float(proposal.amount),
            "currency": proposal.currency,
            "department": proposal.department
        }
        
        workflow_run = await workflow_repo.create_run_with_snapshot(
            target_entity_type="CapexProposal",
            target_entity_id=proposal.id,
            definition_snapshot=definition_snapshot,
            context=context
        )
        
        # Seed initial steps
        steps = await workflow_repo.seed_initial_steps(
            run_id=workflow_run.id,
            definition_snapshot=definition_snapshot
        )
        
        assert len(steps) == 1  # Only finance approval
        assert steps[0].step_id == 'finance_approval'
        
        # Simulate auto-approval execution
        await workflow_repo.mark_step_started(
            run_id=workflow_run.id,
            step_id='finance_approval',
            started_at=datetime.utcnow()
        )
        
        await workflow_repo.mark_step_completed(
            run_id=workflow_run.id,
            step_id='finance_approval',
            status='approved',
            outputs={
                'approved': True,
                'auto_approved': True,
                'reason': 'Below auto-approval threshold'
            },
            completed_at=datetime.utcnow()
        )
        
        # Complete workflow
        await workflow_repo.mark_run_completed(
            run_id=workflow_run.id,
            status='approved',
            outputs={'final_status': 'approved'},
            completed_at=datetime.utcnow()
        )
        
        # Update proposal
        await capex_repo.update_status(
            proposal_id=proposal.id,
            status=ProposalStatus.APPROVED,
            approved_by=TEST_USER_ID
        )
        
        # Verify final state
        await async_session.refresh(proposal)
        await async_session.refresh(workflow_run)
        
        assert proposal.status == ProposalStatus.APPROVED
        assert workflow_run.status == WorkflowRunStatus.APPROVED
        
        # Verify no CFO step was created
        assert len(definition_snapshot['step_groups'][0]['steps']) == 1


class TestManualApproval:
    """Test manual approval flow."""
    
    async def test_submit_manual_then_approve(
        self,
        capex_repo: CapexRepository,
        workflow_repo: WorkflowRepository,
        mock_temporal_client
    ):
        """Test: finance PENDING → decision approve → run APPROVED."""
        
        # Create proposal above auto-threshold but below CFO threshold
        proposal = await capex_repo.create_proposal(
            account_id=TEST_ACCOUNT_ID,
            workspace_id=TEST_WORKSPACE_ID,
            title="Server Upgrade",
            description="Upgrade data center servers",
            amount=Decimal("25000"),  # Above auto (10k) but below CFO (100k)
            currency="USD",
            department="IT",
            requested_by=TEST_USER_ID
        )
        
        # Build workflow
        builder = CapexWorkflowBuilder()
        account_settings = {
            'auto_threshold': 10000,
            'enterprise_threshold': 100000,
            'default_finance_approvers': ['finance.manager@example.com']
        }
        
        workflow_def = builder.build_from_proposal(proposal, account_settings)
        definition_snapshot = builder.to_dict(workflow_def)
        
        # Verify finance step requires manual approval
        finance_step = definition_snapshot['step_groups'][0]['steps'][0]
        assert finance_step['inputs']['auto_approve'] is False
        
        # Create workflow run
        context = {
            "proposal_id": str(proposal.id),
            "amount": float(proposal.amount),
            "currency": proposal.currency,
            "department": proposal.department
        }
        
        workflow_run = await workflow_repo.create_run_with_snapshot(
            target_entity_type="CapexProposal",
            target_entity_id=proposal.id,
            definition_snapshot=definition_snapshot,
            context=context
        )
        
        # Seed and start step
        steps = await workflow_repo.seed_initial_steps(
            run_id=workflow_run.id,
            definition_snapshot=definition_snapshot
        )
        
        step_run = steps[0]
        assert step_run.status == StepRunStatus.PENDING
        assert 'finance.manager@example.com' in step_run.assigned_to
        
        # Simulate manual approval
        await workflow_repo.append_approval(
            step_run_id=step_run.id,
            approver_id_or_email='finance.manager@example.com'
        )
        
        await workflow_repo.mark_step_completed(
            run_id=workflow_run.id,
            step_id='finance_approval',
            status='approved',
            outputs={
                'approved': True,
                'approvers': ['finance.manager@example.com']
            },
            completed_at=datetime.utcnow()
        )
        
        # Complete workflow
        await workflow_repo.mark_run_completed(
            run_id=workflow_run.id,
            status='approved',
            outputs={'final_status': 'approved'},
            completed_at=datetime.utcnow()
        )
        
        # Verify final state
        await async_session.refresh(workflow_run)
        assert workflow_run.status == WorkflowRunStatus.APPROVED


class TestRejection:
    """Test rejection flow."""
    
    async def test_finance_reject(
        self,
        capex_repo: CapexRepository,
        workflow_repo: WorkflowRepository
    ):
        """Test: finance REJECT → proposal + run REJECTED."""
        
        # Create proposal
        proposal = await capex_repo.create_proposal(
            account_id=TEST_ACCOUNT_ID,
            workspace_id=TEST_WORKSPACE_ID,
            title="Questionable Purchase",
            description="Unclear business value",
            amount=Decimal("50000"),
            currency="USD",
            department="Marketing",
            requested_by=TEST_USER_ID
        )
        
        # Create workflow run
        workflow_run = await workflow_repo.create_run_with_snapshot(
            target_entity_type="CapexProposal",
            target_entity_id=proposal.id,
            definition_snapshot={'name': 'Test'},
            context={'proposal_id': str(proposal.id)}
        )
        
        # Create step run
        step_run = await workflow_repo.seed_initial_steps(
            run_id=workflow_run.id,
            definition_snapshot={
                'steps': [
                    {'id': 'finance_approval', 'name': 'Finance Approval'}
                ]
            }
        )
        
        # Reject the step
        await workflow_repo.mark_step_completed(
            run_id=workflow_run.id,
            step_id='finance_approval',
            status='rejected',
            outputs={
                'approved': False,
                'reason': 'Insufficient justification'
            },
            completed_at=datetime.utcnow()
        )
        
        # Complete workflow as rejected
        await workflow_repo.mark_run_completed(
            run_id=workflow_run.id,
            status='rejected',
            outputs={'reason': 'Finance team rejected'},
            completed_at=datetime.utcnow()
        )
        
        # Update proposal
        await capex_repo.update_status(
            proposal_id=proposal.id,
            status=ProposalStatus.REJECTED,
            rejection_reason='Insufficient justification'
        )
        
        # Verify final state
        await async_session.refresh(proposal)
        await async_session.refresh(workflow_run)
        
        assert proposal.status == ProposalStatus.REJECTED
        assert proposal.rejection_reason == 'Insufficient justification'
        assert workflow_run.status == WorkflowRunStatus.REJECTED


class TestWorkflowStatus:
    """Test workflow status queries."""
    
    async def test_status_endpoint(
        self,
        workflow_repo: WorkflowRepository
    ):
        """Test: returns run + steps snapshot."""
        
        # Create workflow run with steps
        workflow_run = await workflow_repo.create_run_with_snapshot(
            target_entity_type="CapexProposal",
            target_entity_id=uuid4(),
            definition_snapshot={
                'name': 'Test Workflow',
                'step_groups': [{
                    'id': 'approvals',
                    'steps': [
                        {'id': 'step1', 'name': 'Step 1'},
                        {'id': 'step2', 'name': 'Step 2'}
                    ]
                }]
            },
            context={'test': True}
        )
        
        # Seed steps
        await workflow_repo.seed_initial_steps(
            run_id=workflow_run.id,
            definition_snapshot=workflow_run.definition_snapshot
        )
        
        # Get run with steps
        run_with_steps = await workflow_repo.get_run_with_steps(workflow_run.id)
        
        assert run_with_steps is not None
        assert run_with_steps.id == workflow_run.id
        assert len(run_with_steps.step_runs) > 0
        assert run_with_steps.definition_snapshot['name'] == 'Test Workflow'


class TestIdempotency:
    """Test idempotent operations."""
    
    async def test_duplicate_proposal_idempotency(
        self,
        capex_repo: CapexRepository
    ):
        """Test: duplicate POST with same idempotency key returns same run."""
        
        # Create first proposal
        proposal1 = await capex_repo.create_proposal(
            account_id=TEST_ACCOUNT_ID,
            workspace_id=TEST_WORKSPACE_ID,
            title="Test Purchase",
            description="Test description",
            amount=Decimal("1000"),
            currency="USD",
            department="IT",
            requested_by=TEST_USER_ID
        )
        
        # Check idempotency with same key
        idempotency_key = f"Test Purchase:1000:IT"
        existing = await capex_repo.check_idempotency(
            account_id=TEST_ACCOUNT_ID,
            idempotency_key=idempotency_key
        )
        
        assert existing is not None
        assert existing.id == proposal1.id
        assert existing.title == "Test Purchase"
        assert existing.amount == Decimal("1000")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])