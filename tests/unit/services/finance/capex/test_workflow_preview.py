"""
Test Workflow Preview Generation

Tests preview workflow generation showing all possible steps.
"""
import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from core_platform.services.finance.capex.workflow.cross_util_workflow_generator import CrossUtilWorkflowGenerator
from core_platform.entities.finance.capex import CrossUtilizationRequest, ApprovalMatrix
from core_platform.exceptions import ResourceNotFoundException, BusinessException


class TestWorkflowPreview:
    """Test suite for workflow preview generation."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        return AsyncMock()

    @pytest.fixture
    def workflow_generator(self, mock_session):
        """Create a workflow generator instance."""
        return CrossUtilWorkflowGenerator(mock_session)

    @pytest.fixture
    def mock_request(self):
        """Create a mock cross-utilization request."""
        request = Mock(spec=CrossUtilizationRequest)
        request.id = uuid4()
        request.account_id = uuid4()
        request.workspace_id = uuid4()
        request.playbook_id = uuid4()
        request.requesting_department_id = uuid4()
        request.type = "internal"
        request.status = "pending"
        request.requested_amount = Decimal("500000")
        request.total_allocated = Decimal("0")
        return request

    @pytest.fixture
    def mock_matrix_with_all_steps(self):
        """Create a mock approval matrix with all step types."""
        matrix = Mock(spec=ApprovalMatrix)
        matrix.id = uuid4()
        matrix.name = "5-10L Cross-Util Matrix"
        matrix.priority = 50
        matrix.conditions = {
            "workflow_type": "cross_utilization",
            "amount_min": 500000,
            "amount_max": 1000000
        }
        matrix.approval_levels = [
            {
                "level": 1,
                "step_type": "initiator_hod",
                "name": "Initiator HOD Review",
                "business_role_code": "HOD",
                "resolver": "requesting_department",
                "when": "always",
                "description": "Initiator's HOD reviews and allocates from department",
                "sla_hours": 48
            },
            {
                "level": 2,
                "step_type": "spg_allocation",
                "name": "SPG Budget Allocation",
                "business_role_code": "SPG",
                "resolver": "account",
                "when": "shortfall_exists",
                "description": "SPG allocates remaining budget from other departments",
                "note": "This step only executes if HOD cannot fulfill full request",
                "sla_hours": 336
            },
            {
                "level": 3,
                "step_type": "donor_hod",
                "name": "Donor HOD Approvals",
                "business_role_code": "HOD",
                "resolver": "donor_departments",
                "when": "always",
                "description": "Donor department HODs approve budget release",
                "note": "Exact approvers determined after allocation",
                "sla_hours": 72
            },
            {
                "level": 4,
                "step_type": "senior_approval",
                "name": "VP Approval",
                "business_role_code": "VP",
                "resolver": "account",
                "when": "always",
                "description": "VP approves cross-utilization",
                "sla_hours": 48
            }
        ]
        return matrix

    async def test_preview_all_step_types(self, workflow_generator, mock_request, mock_matrix_with_all_steps):
        """Test preview generation with all step types."""
        # Mock request repository
        workflow_generator.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Mock matrix repository
        workflow_generator.matrix_repo.find_by_playbook = AsyncMock(
            return_value=[mock_matrix_with_all_steps]
        )

        # Execute
        preview = await workflow_generator.generate_preview_workflow(
            request_id=mock_request.id,
            account_id=mock_request.account_id
        )

        # Assertions
        assert preview['workflow_type'] == 'cross_utilization'
        assert preview['request_type'] == 'internal'
        assert preview['total_possible_steps'] == 4
        assert preview['has_conditional_steps'] is True
        assert preview['has_dynamic_steps'] is True

        # Check all steps are present
        steps = preview['steps']
        assert len(steps) == 4

        # Step 1: Initiator HOD (always)
        assert steps[0]['step_type'] == 'initiator_hod'
        assert steps[0]['execution_type'] == 'Always'
        assert steps[0]['is_conditional'] is False
        assert steps[0]['is_dynamic'] is False

        # Step 2: SPG (conditional)
        assert steps[1]['step_type'] == 'spg_allocation'
        assert steps[1]['execution_type'] == 'Conditional (may be skipped)'
        assert steps[1]['is_conditional'] is True
        assert steps[1]['when_condition'] == 'shortfall_exists'

        # Step 3: Donor HOD (dynamic)
        assert steps[2]['step_type'] == 'donor_hod'
        assert steps[2]['execution_type'] == 'Dynamic (generated after allocation)'
        assert steps[2]['is_dynamic'] is True
        assert steps[2]['parallel_execution'] is True

        # Step 4: Senior approval (always)
        assert steps[3]['step_type'] == 'senior_approval'
        assert steps[3]['execution_type'] == 'Always'

    async def test_preview_condition_descriptions(self, workflow_generator, mock_request):
        """Test condition descriptions are human-readable."""
        # Create matrix with various conditions
        matrix = Mock(spec=ApprovalMatrix)
        matrix.id = uuid4()
        matrix.name = "Test Matrix"
        matrix.priority = 50
        matrix.conditions = {
            "workflow_type": "cross_utilization",
            "amount_min": 0,
            "amount_max": 10000000
        }
        matrix.approval_levels = [
            {
                "level": 1,
                "step_type": "initiator_hod",
                "name": "Always Step",
                "business_role_code": "HOD",
                "when": "always",
                "sla_hours": 48
            },
            {
                "level": 2,
                "step_type": "spg_allocation",
                "name": "Shortfall Step",
                "business_role_code": "SPG",
                "when": "shortfall_exists",
                "sla_hours": 336
            },
            {
                "level": 3,
                "step_type": "senior_approval",
                "name": "External Only",
                "business_role_code": "VP",
                "when": "external_request",
                "sla_hours": 48
            },
            {
                "level": 4,
                "step_type": "senior_approval",
                "name": "Custom Condition",
                "business_role_code": "EVP",
                "when": "request.type == 'external'",
                "sla_hours": 48
            }
        ]

        # Mock repositories
        workflow_generator.request_repo.get_by_id = AsyncMock(return_value=mock_request)
        workflow_generator.matrix_repo.find_by_playbook = AsyncMock(return_value=[matrix])

        # Execute
        preview = await workflow_generator.generate_preview_workflow(
            request_id=mock_request.id,
            account_id=mock_request.account_id
        )

        steps = preview['steps']

        # Check condition descriptions
        assert steps[0]['condition_description'] == "This step always executes"
        assert steps[1]['condition_description'] == "Executes only if HOD cannot fulfill full request"
        assert steps[2]['condition_description'] == "Executes only for external requests"
        assert steps[3]['condition_description'] == "Executes if request.type == 'external'"

    async def test_preview_approver_types(self, workflow_generator, mock_request, mock_matrix_with_all_steps):
        """Test approver types are correctly identified."""
        # Mock repositories
        workflow_generator.request_repo.get_by_id = AsyncMock(return_value=mock_request)
        workflow_generator.matrix_repo.find_by_playbook = AsyncMock(
            return_value=[mock_matrix_with_all_steps]
        )

        # Execute
        preview = await workflow_generator.generate_preview_workflow(
            request_id=mock_request.id,
            account_id=mock_request.account_id
        )

        steps = preview['steps']

        # Check approver types
        assert steps[0]['approver_type'] == "Requesting Department HOD"
        assert steps[0]['department'] == "Requesting Department"

        assert steps[1]['approver_type'] == "Strategic Planning Group (SPG)"
        assert steps[1]['department'] == "Account Level"

        assert steps[2]['approver_type'] == "Donor Department HOD(s)"
        assert steps[2]['department'] == "Donor Departments (determined after allocation)"

        assert steps[3]['approver_type'] == "Senior Leadership (VP)"
        assert steps[3]['department'] == "Account Level"

    async def test_preview_request_not_found(self, workflow_generator):
        """Test preview generation when request not found."""
        # Mock request repository to return None
        workflow_generator.request_repo.get_by_id = AsyncMock(return_value=None)

        # Execute and expect error
        with pytest.raises(ResourceNotFoundException) as exc_info:
            await workflow_generator.generate_preview_workflow(
                request_id=uuid4(),
                account_id=uuid4()
            )

        assert "not found" in str(exc_info.value)

    async def test_preview_no_matrix_found(self, workflow_generator, mock_request):
        """Test preview generation when no matching matrix found."""
        # Mock request repository
        workflow_generator.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Mock matrix repository to return empty list
        workflow_generator.matrix_repo.find_by_playbook = AsyncMock(return_value=[])

        # Execute and expect error
        with pytest.raises(BusinessException) as exc_info:
            await workflow_generator.generate_preview_workflow(
                request_id=mock_request.id,
                account_id=mock_request.account_id
            )

        assert "No approval matrix found" in str(exc_info.value)

    async def test_preview_minimal_matrix(self, workflow_generator, mock_request):
        """Test preview with minimal matrix (only initiator HOD)."""
        # Create minimal matrix
        matrix = Mock(spec=ApprovalMatrix)
        matrix.id = uuid4()
        matrix.name = "Minimal Matrix"
        matrix.priority = 50
        matrix.conditions = {
            "workflow_type": "cross_utilization",
            "amount_min": 0
        }
        matrix.approval_levels = [
            {
                "level": 1,
                "step_type": "initiator_hod",
                "name": "HOD Review",
                "business_role_code": "HOD",
                "when": "always",
                "sla_hours": 48
            }
        ]

        # Mock repositories
        workflow_generator.request_repo.get_by_id = AsyncMock(return_value=mock_request)
        workflow_generator.matrix_repo.find_by_playbook = AsyncMock(return_value=[matrix])

        # Execute
        preview = await workflow_generator.generate_preview_workflow(
            request_id=mock_request.id,
            account_id=mock_request.account_id
        )

        # Assertions
        assert preview['total_possible_steps'] == 1
        assert preview['has_conditional_steps'] is False
        assert preview['has_dynamic_steps'] is False

    async def test_preview_external_request(self, workflow_generator, mock_request, mock_matrix_with_all_steps):
        """Test preview for external request type."""
        # Change request to external
        mock_request.type = "external"

        # Mock repositories
        workflow_generator.request_repo.get_by_id = AsyncMock(return_value=mock_request)
        workflow_generator.matrix_repo.find_by_playbook = AsyncMock(
            return_value=[mock_matrix_with_all_steps]
        )

        # Execute
        preview = await workflow_generator.generate_preview_workflow(
            request_id=mock_request.id,
            account_id=mock_request.account_id
        )

        # Assertions
        assert preview['request_type'] == 'external'
        assert preview['workflow_type'] == 'cross_utilization'

    async def test_get_execution_type_helper(self, workflow_generator):
        """Test _get_execution_type helper method."""
        # Test dynamic
        result = workflow_generator._get_execution_type(is_conditional=False, is_dynamic=True)
        assert result == "Dynamic (generated after allocation)"

        # Test conditional
        result = workflow_generator._get_execution_type(is_conditional=True, is_dynamic=False)
        assert result == "Conditional (may be skipped)"

        # Test always
        result = workflow_generator._get_execution_type(is_conditional=False, is_dynamic=False)
        assert result == "Always"

    async def test_get_condition_description_helper(self, workflow_generator):
        """Test _get_condition_description helper method."""
        # Built-in conditions
        assert workflow_generator._get_condition_description("always") == "This step always executes"
        assert "cannot fulfill" in workflow_generator._get_condition_description("shortfall_exists")
        assert "external requests" in workflow_generator._get_condition_description("external_request")

        # Expression conditions
        assert "Executes if" in workflow_generator._get_condition_description("amount > 100000")
        assert "Executes if" in workflow_generator._get_condition_description("status == 'approved'")
        assert "Executes if" in workflow_generator._get_condition_description("count != 0")
