"""
Test TAT (Turn Around Time) metrics calculation for CapEx approvals.
"""
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, AsyncMock, patch
from uuid import UUID, uuid4

from core_platform.services.finance.capex.approval_service import ApprovalService
from core_platform.entities.finance.capex.capex_proposal import CapExProposal


class TestTATMetrics:
    """Test suite for TAT metrics calculation."""
    
    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        session = AsyncMock()
        return session
    
    @pytest.fixture
    def approval_service(self, mock_session):
        """Create an approval service instance."""
        return ApprovalService(mock_session)
    
    @pytest.fixture
    def sample_proposal(self):
        """Create a sample proposal with timestamps."""
        proposal = Mock(spec=CapExProposal)
        proposal.id = uuid4()
        proposal.created_at = datetime.now(timezone.utc) - timedelta(days=2)
        proposal.submitted_at = datetime.now(timezone.utc) - timedelta(hours=36)
        proposal.workspace_id = uuid4()
        proposal.workflow_run_id = uuid4()
        proposal.status = "pending_approval"
        proposal.sla_hours = 72  # 3 days SLA
        return proposal
    
    def test_tat_metrics_calculation(self, approval_service, sample_proposal):
        """Test basic TAT metrics calculation."""
        # Calculate TAT metrics
        metrics = approval_service._calculate_tat_metrics(sample_proposal)
        
        # Assertions
        assert metrics is not None
        assert 'days_since_creation' in metrics
        assert 'hours_since_creation' in metrics
        assert 'days_since_submission' in metrics
        assert 'hours_since_submission' in metrics
        assert 'sla_status' in metrics
        assert 'sla_hours_remaining' in metrics
        assert 'urgency' in metrics
        
        # Check specific values
        assert metrics['days_since_creation'] >= 2
        assert metrics['hours_since_submission'] >= 36
        assert metrics['sla_hours'] == 72
    
    def test_sla_status_on_time(self, approval_service):
        """Test SLA status when within time limit."""
        proposal = Mock(spec=CapExProposal)
        proposal.created_at = datetime.now(timezone.utc) - timedelta(hours=24)
        proposal.submitted_at = datetime.now(timezone.utc) - timedelta(hours=12)
        proposal.sla_hours = 72
        
        metrics = approval_service._calculate_tat_metrics(proposal)
        
        assert metrics['sla_status'] == 'on_time'
        assert metrics['sla_hours_remaining'] > 0
        assert metrics['urgency'] == 'low'
    
    def test_sla_status_overdue(self, approval_service):
        """Test SLA status when overdue."""
        proposal = Mock(spec=CapExProposal)
        proposal.created_at = datetime.now(timezone.utc) - timedelta(days=5)
        proposal.submitted_at = datetime.now(timezone.utc) - timedelta(days=4)
        proposal.sla_hours = 72
        
        metrics = approval_service._calculate_tat_metrics(proposal)
        
        assert metrics['sla_status'] == 'overdue'
        assert metrics['sla_hours_remaining'] == 0
        assert metrics['urgency'] == 'critical'
    
    def test_urgency_levels(self, approval_service):
        """Test different urgency levels based on SLA remaining."""
        # Critical - overdue
        proposal_critical = Mock(spec=CapExProposal)
        proposal_critical.created_at = datetime.now(timezone.utc) - timedelta(days=5)
        proposal_critical.submitted_at = datetime.now(timezone.utc) - timedelta(days=4)
        proposal_critical.sla_hours = 72
        
        metrics_critical = approval_service._calculate_tat_metrics(proposal_critical)
        assert metrics_critical['urgency'] == 'critical'
        
        # High - less than 12 hours remaining
        proposal_high = Mock(spec=CapExProposal)
        proposal_high.created_at = datetime.now(timezone.utc) - timedelta(hours=65)
        proposal_high.submitted_at = datetime.now(timezone.utc) - timedelta(hours=65)
        proposal_high.sla_hours = 72
        
        metrics_high = approval_service._calculate_tat_metrics(proposal_high)
        assert metrics_high['urgency'] == 'high'
        
        # Medium - less than 24 hours remaining
        proposal_medium = Mock(spec=CapExProposal)
        proposal_medium.created_at = datetime.now(timezone.utc) - timedelta(hours=55)
        proposal_medium.submitted_at = datetime.now(timezone.utc) - timedelta(hours=55)
        proposal_medium.sla_hours = 72
        
        metrics_medium = approval_service._calculate_tat_metrics(proposal_medium)
        assert metrics_medium['urgency'] == 'medium'
        
        # Low - more than 24 hours remaining
        proposal_low = Mock(spec=CapExProposal)
        proposal_low.created_at = datetime.now(timezone.utc) - timedelta(hours=24)
        proposal_low.submitted_at = datetime.now(timezone.utc) - timedelta(hours=24)
        proposal_low.sla_hours = 72
        
        metrics_low = approval_service._calculate_tat_metrics(proposal_low)
        assert metrics_low['urgency'] == 'low'
    
    def test_sla_percentage_calculation(self, approval_service):
        """Test SLA percentage calculation."""
        proposal = Mock(spec=CapExProposal)
        proposal.created_at = datetime.now(timezone.utc) - timedelta(hours=48)
        proposal.submitted_at = datetime.now(timezone.utc) - timedelta(hours=36)  # 50% of 72 hours
        proposal.sla_hours = 72
        
        metrics = approval_service._calculate_tat_metrics(proposal)
        
        assert metrics['sla_percentage'] == 50
    
    def test_tat_metrics_without_submission(self, approval_service):
        """Test TAT metrics when proposal not yet submitted."""
        proposal = Mock(spec=CapExProposal)
        proposal.created_at = datetime.now(timezone.utc) - timedelta(days=1)
        proposal.submitted_at = None
        
        metrics = approval_service._calculate_tat_metrics(proposal)
        
        assert metrics is not None
        assert 'days_since_creation' in metrics
        assert 'days_since_submission' not in metrics
        assert 'sla_status' not in metrics
    
    def test_tat_metrics_with_none_proposal(self, approval_service):
        """Test TAT metrics with None proposal."""
        metrics = approval_service._calculate_tat_metrics(None)
        assert metrics is None
    
    def test_tat_metrics_error_handling(self, approval_service):
        """Test error handling in TAT metrics calculation."""
        # Create a proposal that will cause an error
        proposal = Mock(spec=CapExProposal)
        proposal.created_at = "invalid_date"  # This will cause an error
        
        metrics = approval_service._calculate_tat_metrics(proposal)
        
        # Should return None on error
        assert metrics is None
    
    @pytest.mark.asyncio
    async def test_tat_metrics_in_list_approvals(self, approval_service, sample_proposal):
        """Test TAT metrics are included in list_user_approvals response."""
        # Mock dependencies
        approval_service.proposal_service = AsyncMock()
        approval_service.workflow_query = AsyncMock()
        approval_service.user_service = AsyncMock()
        
        # Setup mock returns
        approval_service.workflow_query.list_pending_approvals.return_value = {
            "success": True,
            "data": {
                "approvals": [{
                    "proposal_id": str(sample_proposal.id),
                    "workflow_info": {
                        "current_step": 1,
                        "total_steps": 3,
                        "current_step_name": "Manager Approval"
                    }
                }],
                "total": 1
            }
        }
        
        approval_service.proposal_service.get_proposal_by_id.return_value = sample_proposal
        
        # Call the method
        result = await approval_service.list_user_approvals(
            user_id=uuid4(),
            workspace_id=uuid4()
        )
        
        # Check that TAT metrics are included
        assert result.success
        assert len(result.data['approvals']) == 1
        approval = result.data['approvals'][0]
        assert 'tat_metrics' in approval
        assert approval['tat_metrics'] is not None
        assert 'sla_status' in approval['tat_metrics']
        assert 'urgency' in approval['tat_metrics']