"""
Test approval escalation functionality for CapEx approvals.
"""
import pytest
from datetime import datetime, timezone
from unittest.mock import Mock, AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from core_platform.services.finance.capex.approval_service import ApprovalService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance.capex.capex_proposal import CapExProposal


class TestApprovalEscalation:
    """Test suite for approval escalation functionality."""
    
    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        session = AsyncMock()
        return session
    
    @pytest.fixture
    def approval_service(self, mock_session):
        """Create an approval service instance with mocked dependencies."""
        service = ApprovalService(mock_session)
        service.proposal_service = AsyncMock()
        service.workflow_query = AsyncMock()
        service.workflow_execution = AsyncMock()
        return service
    
    @pytest.fixture
    def sample_proposal(self):
        """Create a sample proposal with workflow."""
        proposal = Mock(spec=CapExProposal)
        proposal.id = uuid4()
        proposal.workspace_id = uuid4()
        proposal.workflow_run_id = uuid4()
        proposal.status = "pending_approval"
        proposal.amount = 1000000
        return proposal
    
    @pytest.fixture
    def sample_workflow_run(self):
        """Create a sample workflow run."""
        return {
            "id": str(uuid4()),
            "current_step_name": "Manager Approval",
            "current_step_run_id": str(uuid4()),
            "current_approver": "manager@example.com",
            "status": "in_progress"
        }
    
    @pytest.mark.asyncio
    async def test_escalate_approval_success(self, approval_service, sample_proposal, sample_workflow_run):
        """Test successful approval escalation."""
        # Setup mocks
        approval_service.proposal_service.get_proposal_by_id.return_value = sample_proposal
        approval_service.workflow_query.get_workflow_run.return_value = sample_workflow_run
        
        # Mock UserRoleService
        mock_user = Mock()
        mock_user.id = uuid4()
        with patch('core_platform.services.finance.capex.approval_service.UserRoleService') as MockUserRoleService:
            mock_role_service = AsyncMock()
            mock_role_service.get_users_by_role_name.return_value = [mock_user]
            MockUserRoleService.return_value = mock_role_service
            
            # Call escalate method
            result = await approval_service.escalate_approval(
                proposal_id=sample_proposal.id,
                user_id=uuid4(),
                escalate_to_role="CEO",
                reason="Urgent approval needed",
                urgent=True
            )
        
        # Assertions
        assert result.success
        assert result.data['escalated_to_role'] == "CEO"
        assert result.data['urgent'] is True
        assert result.data['reason'] == "Urgent approval needed"
        assert result.data['status'] == "escalated_and_reassigned"
        assert 'new_approver_id' in result.data
        
        # Verify workflow reassignment was called
        approval_service.workflow_execution.reassign_step.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_escalate_approval_no_proposal(self, approval_service):
        """Test escalation when proposal not found."""
        # Setup mocks
        approval_service.proposal_service.get_proposal_by_id.return_value = None
        
        # Call escalate method
        result = await approval_service.escalate_approval(
            proposal_id=uuid4(),
            user_id=uuid4(),
            escalate_to_role="CEO",
            reason="Test"
        )
        
        # Assertions
        assert not result.success
        assert "Proposal not found" in result.message
        assert "PROPOSAL_NOT_FOUND" in result.errors
    
    @pytest.mark.asyncio
    async def test_escalate_approval_no_workflow(self, approval_service, sample_proposal):
        """Test escalation when no active workflow."""
        # Setup mocks
        sample_proposal.workflow_run_id = None
        approval_service.proposal_service.get_proposal_by_id.return_value = sample_proposal
        
        # Call escalate method
        result = await approval_service.escalate_approval(
            proposal_id=sample_proposal.id,
            user_id=uuid4(),
            escalate_to_role="CEO",
            reason="Test"
        )
        
        # Assertions
        assert not result.success
        assert "No active workflow" in result.message
        assert "NO_ACTIVE_WORKFLOW" in result.errors
    
    @pytest.mark.asyncio
    async def test_escalate_approval_no_users_with_role(self, approval_service, sample_proposal, sample_workflow_run):
        """Test escalation when no users have the target role."""
        # Setup mocks
        approval_service.proposal_service.get_proposal_by_id.return_value = sample_proposal
        approval_service.workflow_query.get_workflow_run.return_value = sample_workflow_run
        
        with patch('core_platform.services.finance.capex.approval_service.UserRoleService') as MockUserRoleService:
            mock_role_service = AsyncMock()
            mock_role_service.get_users_by_role_name.return_value = []  # No users with role
            MockUserRoleService.return_value = mock_role_service
            
            # Call escalate method
            result = await approval_service.escalate_approval(
                proposal_id=sample_proposal.id,
                user_id=uuid4(),
                escalate_to_role="CEO",
                reason="Test"
            )
        
        # Assertions
        assert result.success
        assert result.data['status'] == "escalated_pending_assignment"
        assert 'new_approver_id' not in result.data
    
    @pytest.mark.asyncio
    async def test_escalate_approval_reassignment_fails(self, approval_service, sample_proposal, sample_workflow_run):
        """Test escalation when workflow reassignment fails."""
        # Setup mocks
        approval_service.proposal_service.get_proposal_by_id.return_value = sample_proposal
        approval_service.workflow_query.get_workflow_run.return_value = sample_workflow_run
        
        # Make reassign_step throw an error
        approval_service.workflow_execution.reassign_step.side_effect = Exception("Reassignment failed")
        
        with patch('core_platform.services.finance.capex.approval_service.UserRoleService') as MockUserRoleService:
            mock_user = Mock()
            mock_user.id = uuid4()
            mock_role_service = AsyncMock()
            mock_role_service.get_users_by_role_name.return_value = [mock_user]
            MockUserRoleService.return_value = mock_role_service
            
            # Call escalate method
            result = await approval_service.escalate_approval(
                proposal_id=sample_proposal.id,
                user_id=uuid4(),
                escalate_to_role="CEO",
                reason="Test"
            )
        
        # Assertions
        assert result.success  # Should still succeed but with different status
        assert result.data['status'] == "escalated_notification_only"
        assert 'new_approver_id' not in result.data
    
    @pytest.mark.asyncio
    async def test_escalate_approval_with_metadata(self, approval_service, sample_proposal, sample_workflow_run):
        """Test escalation captures all metadata correctly."""
        # Setup mocks
        approval_service.proposal_service.get_proposal_by_id.return_value = sample_proposal
        approval_service.workflow_query.get_workflow_run.return_value = sample_workflow_run
        
        user_id = uuid4()
        
        with patch('core_platform.services.finance.capex.approval_service.UserRoleService') as MockUserRoleService:
            mock_user = Mock()
            mock_user.id = uuid4()
            mock_role_service = AsyncMock()
            mock_role_service.get_users_by_role_name.return_value = [mock_user]
            MockUserRoleService.return_value = mock_role_service
            
            # Call escalate method
            result = await approval_service.escalate_approval(
                proposal_id=sample_proposal.id,
                user_id=user_id,
                escalate_to_role="CFO",
                reason="Budget exceeded threshold",
                urgent=False
            )
        
        # Assertions
        assert result.success
        assert result.data['proposal_id'] == str(sample_proposal.id)
        assert result.data['escalated_by'] == str(user_id)
        assert result.data['escalated_to_role'] == "CFO"
        assert result.data['reason'] == "Budget exceeded threshold"
        assert result.data['urgent'] is False
        assert result.data['original_approver'] == sample_workflow_run['current_approver']
        assert result.data['workflow_step'] == sample_workflow_run['current_step_name']
        assert 'escalated_at' in result.data
    
    @pytest.mark.asyncio
    async def test_escalate_approval_exception_handling(self, approval_service):
        """Test escalation handles unexpected exceptions."""
        # Make get_proposal_by_id throw an exception
        approval_service.proposal_service.get_proposal_by_id.side_effect = Exception("Database error")
        
        # Call escalate method
        result = await approval_service.escalate_approval(
            proposal_id=uuid4(),
            user_id=uuid4(),
            escalate_to_role="CEO",
            reason="Test"
        )
        
        # Assertions
        assert not result.success
        assert "Failed to escalate approval" in result.message
        assert "Database error" in str(result.errors)
    
    @pytest.mark.asyncio
    async def test_escalation_audit_trail(self, approval_service, sample_proposal, sample_workflow_run):
        """Test that escalation creates proper audit trail."""
        # Setup mocks
        approval_service.proposal_service.get_proposal_by_id.return_value = sample_proposal
        approval_service.workflow_query.get_workflow_run.return_value = sample_workflow_run
        
        with patch('core_platform.services.finance.capex.approval_service.UserRoleService') as MockUserRoleService:
            mock_user = Mock()
            mock_user.id = uuid4()
            mock_role_service = AsyncMock()
            mock_role_service.get_users_by_role_name.return_value = [mock_user]
            MockUserRoleService.return_value = mock_role_service
            
            with patch('core_platform.services.finance.capex.approval_service.logger') as mock_logger:
                # Call escalate method
                result = await approval_service.escalate_approval(
                    proposal_id=sample_proposal.id,
                    user_id=uuid4(),
                    escalate_to_role="CEO",
                    reason="Urgent",
                    urgent=True
                )
                
                # Verify logging was called
                mock_logger.info.assert_called()
                log_call = mock_logger.info.call_args
                assert "Approval escalated" in log_call[0][0]
                assert log_call[1]['extra']['escalated_to'] == "CEO"
                assert log_call[1]['extra']['urgent'] is True