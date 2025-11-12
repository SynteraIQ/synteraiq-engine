"""
Test SPG Allocation for Cross-Utilization

Tests SPG's ability to allocate budget from ANY department.
"""
import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from core_platform.services.finance.capex.budget.cross_utilization_service import CrossUtilizationService
from core_platform.entities.finance.capex import CrossUtilizationRequest
from core_platform.exceptions import ResourceNotFoundException, ValidationException


class TestSPGAllocation:
    """Test suite for SPG allocation from any department."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        session = AsyncMock()
        return session

    @pytest.fixture
    def spg_service(self, mock_session):
        """Create a cross-utilization service instance."""
        return CrossUtilizationService(mock_session)

    @pytest.fixture
    def mock_request(self):
        """Create a mock cross-utilization request."""
        request = Mock(spec=CrossUtilizationRequest)
        request.id = uuid4()
        request.account_id = uuid4()
        request.workspace_id = uuid4()
        request.requesting_department_id = uuid4()
        request.type = "external"
        request.status = "pending_spg_allocation"
        request.requested_amount = Decimal("500000")
        request.total_allocated = Decimal("0")
        request.spg_context = None
        return request

    @pytest.fixture
    def mock_aop_project(self):
        """Create a mock AOP project."""
        def create_project(project_id, dept_id, name="Test Project"):
            project = Mock()
            project.id = project_id
            project.department_id = dept_id
            project.name = name
            project.project_no = f"PRJ-{str(project_id)[:8]}"
            return project
        return create_project

    @pytest.fixture
    def mock_budget_allocation(self):
        """Create a mock budget allocation."""
        def create_budget(alloc_id, total=Decimal("1000000"), available=Decimal("800000")):
            budget = Mock()
            budget.id = alloc_id
            budget.total_budget = total
            budget.available_budget = available
            return budget
        return create_budget

    async def test_spg_allocate_single_department(self, spg_service, mock_request, mock_aop_project, mock_budget_allocation):
        """Test SPG allocating from a single department."""
        # Setup
        project_id = uuid4()
        dept_id = uuid4()
        alloc_id = uuid4()

        # Mock request repository
        spg_service.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Mock AOP project from different department
        with patch('core_platform.repositories.finance.capex.AOPProjectRepository') as mock_aop_repo:
            mock_aop_instance = AsyncMock()
            mock_aop_instance.get_by_id = AsyncMock(return_value=mock_aop_project(project_id, dept_id))
            mock_aop_repo.return_value = mock_aop_instance

            # Mock budget allocation
            with patch('core_platform.repositories.finance.budget_allocation_repository.BudgetAllocationRepository') as mock_budget_repo:
                mock_budget_instance = AsyncMock()
                mock_budget_instance.list_by_filters = AsyncMock(
                    return_value=([mock_budget_allocation(alloc_id)], 1)
                )
                mock_budget_repo.return_value = mock_budget_instance

                # Mock budget mutation service
                spg_service._budget_mutation_service = AsyncMock()
                spg_service._budget_mutation_service.reserve_cross_util_allocation = AsyncMock()

                # Mock workflow generator
                with patch('core_platform.services.finance.capex.workflow.cross_util_workflow_generator.CrossUtilWorkflowGenerator') as mock_gen:
                    mock_gen_instance = AsyncMock()
                    mock_gen_instance.generate_donor_hod_steps = AsyncMock(return_value=[
                        {"step_id": "donor_hod_1", "approver_name": "Test HOD", "department_id": str(dept_id), "amount": 300000}
                    ])
                    mock_gen.return_value = mock_gen_instance

                    # Execute
                    result = await spg_service.allocate_from_any_department(
                        request_id=mock_request.id,
                        account_id=mock_request.account_id,
                        project_allocations=[
                            {"aop_project_id": str(project_id), "allocated_amount": 300000}
                        ],
                        allocated_by=uuid4(),
                        allocated_by_role='spg'
                    )

        # Assertions
        assert result.success is True
        assert result.data['total_allocated'] == 300000.0
        assert result.data['allocated_by_role'] == 'spg'
        assert result.data['donor_departments_count'] == 1
        assert mock_request.total_allocated == Decimal("300000")

    async def test_spg_allocate_multiple_departments(self, spg_service, mock_request, mock_aop_project, mock_budget_allocation):
        """Test SPG allocating from multiple departments (cross-department)."""
        # Setup
        project1_id = uuid4()
        project2_id = uuid4()
        dept1_id = uuid4()
        dept2_id = uuid4()
        alloc1_id = uuid4()
        alloc2_id = uuid4()

        # Mock request repository
        spg_service.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Track project calls
        projects = {
            project1_id: mock_aop_project(project1_id, dept1_id, "Dept 1 Project"),
            project2_id: mock_aop_project(project2_id, dept2_id, "Dept 2 Project")
        }

        async def get_project(pid):
            return projects.get(pid)

        # Mock AOP project repository
        with patch('core_platform.repositories.finance.capex.AOPProjectRepository') as mock_aop_repo:
            mock_aop_instance = AsyncMock()
            mock_aop_instance.get_by_id = get_project
            mock_aop_repo.return_value = mock_aop_instance

            # Mock budget allocations
            budgets = {
                project1_id: [mock_budget_allocation(alloc1_id)],
                project2_id: [mock_budget_allocation(alloc2_id)]
            }

            async def get_budget(entity_id=None, **kwargs):
                return (budgets.get(entity_id, []), len(budgets.get(entity_id, [])))

            with patch('core_platform.repositories.finance.budget_allocation_repository.BudgetAllocationRepository') as mock_budget_repo:
                mock_budget_instance = AsyncMock()
                mock_budget_instance.list_by_filters = get_budget
                mock_budget_repo.return_value = mock_budget_instance

                # Mock budget mutation service
                spg_service._budget_mutation_service = AsyncMock()
                spg_service._budget_mutation_service.reserve_cross_util_allocation = AsyncMock()

                # Mock workflow generator
                with patch('core_platform.services.finance.capex.workflow.cross_util_workflow_generator.CrossUtilWorkflowGenerator') as mock_gen:
                    mock_gen_instance = AsyncMock()
                    mock_gen_instance.generate_donor_hod_steps = AsyncMock(return_value=[
                        {"step_id": "donor_hod_1", "approver_name": "Dept 1 HOD", "department_id": str(dept1_id), "amount": 200000},
                        {"step_id": "donor_hod_2", "approver_name": "Dept 2 HOD", "department_id": str(dept2_id), "amount": 300000}
                    ])
                    mock_gen.return_value = mock_gen_instance

                    # Execute - allocate from 2 different departments
                    result = await spg_service.allocate_from_any_department(
                        request_id=mock_request.id,
                        account_id=mock_request.account_id,
                        project_allocations=[
                            {"aop_project_id": str(project1_id), "allocated_amount": 200000},
                            {"aop_project_id": str(project2_id), "allocated_amount": 300000}
                        ],
                        allocated_by=uuid4(),
                        allocated_by_role='spg'
                    )

        # Assertions
        assert result.success is True
        assert result.data['total_allocated'] == 500000.0
        assert result.data['allocated_by_role'] == 'spg'
        assert result.data['donor_departments_count'] == 2  # Cross-department!
        assert result.data['allocation_complete'] is True
        assert mock_request.status == 'allocated'

    async def test_spg_allocation_shortfall(self, spg_service, mock_request, mock_aop_project, mock_budget_allocation):
        """Test SPG partial allocation with shortfall."""
        # Setup
        project_id = uuid4()
        dept_id = uuid4()
        alloc_id = uuid4()

        # Mock request repository
        spg_service.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Mock AOP project
        with patch('core_platform.repositories.finance.capex.AOPProjectRepository') as mock_aop_repo:
            mock_aop_instance = AsyncMock()
            mock_aop_instance.get_by_id = AsyncMock(return_value=mock_aop_project(project_id, dept_id))
            mock_aop_repo.return_value = mock_aop_instance

            # Mock budget allocation
            with patch('core_platform.repositories.finance.budget_allocation_repository.BudgetAllocationRepository') as mock_budget_repo:
                mock_budget_instance = AsyncMock()
                mock_budget_instance.list_by_filters = AsyncMock(
                    return_value=([mock_budget_allocation(alloc_id)], 1)
                )
                mock_budget_repo.return_value = mock_budget_instance

                # Mock budget mutation service
                spg_service._budget_mutation_service = AsyncMock()
                spg_service._budget_mutation_service.reserve_cross_util_allocation = AsyncMock()

                # Mock workflow generator
                with patch('core_platform.services.finance.capex.workflow.cross_util_workflow_generator.CrossUtilWorkflowGenerator') as mock_gen:
                    mock_gen_instance = AsyncMock()
                    mock_gen_instance.generate_donor_hod_steps = AsyncMock(return_value=[])
                    mock_gen.return_value = mock_gen_instance

                    # Execute - allocate only 250K out of 500K requested
                    result = await spg_service.allocate_from_any_department(
                        request_id=mock_request.id,
                        account_id=mock_request.account_id,
                        project_allocations=[
                            {"aop_project_id": str(project_id), "allocated_amount": 250000}
                        ],
                        allocated_by=uuid4(),
                        allocated_by_role='spg'
                    )

        # Assertions
        assert result.success is True
        assert result.data['total_allocated'] == 250000.0
        assert result.data['shortfall'] == 250000.0
        assert result.data['allocation_complete'] is False
        assert mock_request.status != 'allocated'  # Should still be pending

    async def test_spg_invalid_project_id(self, spg_service, mock_request):
        """Test SPG allocation with invalid project ID."""
        # Mock request repository
        spg_service.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Execute with invalid project ID
        with pytest.raises(ValidationException) as exc_info:
            await spg_service.allocate_from_any_department(
                request_id=mock_request.id,
                account_id=mock_request.account_id,
                project_allocations=[
                    {"aop_project_id": "not-a-uuid", "allocated_amount": 100000}
                ],
                allocated_by=uuid4(),
                allocated_by_role='spg'
            )

        assert "Invalid aop_project_id format" in str(exc_info.value)

    async def test_spg_empty_allocations(self, spg_service, mock_request):
        """Test SPG allocation with empty allocations list."""
        # Mock request repository
        spg_service.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Execute with empty list
        with pytest.raises(ValidationException) as exc_info:
            await spg_service.allocate_from_any_department(
                request_id=mock_request.id,
                account_id=mock_request.account_id,
                project_allocations=[],
                allocated_by=uuid4(),
                allocated_by_role='spg'
            )

        assert "At least one allocation is required" in str(exc_info.value)

    async def test_spg_cumulative_allocation(self, spg_service, mock_request, mock_aop_project, mock_budget_allocation):
        """Test SPG adding to existing HOD allocation (cumulative)."""
        # Setup - HOD already allocated 200K
        mock_request.total_allocated = Decimal("200000")

        project_id = uuid4()
        dept_id = uuid4()
        alloc_id = uuid4()

        # Mock request repository
        spg_service.request_repo.get_by_id = AsyncMock(return_value=mock_request)

        # Mock AOP project
        with patch('core_platform.repositories.finance.capex.AOPProjectRepository') as mock_aop_repo:
            mock_aop_instance = AsyncMock()
            mock_aop_instance.get_by_id = AsyncMock(return_value=mock_aop_project(project_id, dept_id))
            mock_aop_repo.return_value = mock_aop_instance

            # Mock budget allocation
            with patch('core_platform.repositories.finance.budget_allocation_repository.BudgetAllocationRepository') as mock_budget_repo:
                mock_budget_instance = AsyncMock()
                mock_budget_instance.list_by_filters = AsyncMock(
                    return_value=([mock_budget_allocation(alloc_id)], 1)
                )
                mock_budget_repo.return_value = mock_budget_instance

                # Mock budget mutation service
                spg_service._budget_mutation_service = AsyncMock()
                spg_service._budget_mutation_service.reserve_cross_util_allocation = AsyncMock()

                # Mock workflow generator
                with patch('core_platform.services.finance.capex.workflow.cross_util_workflow_generator.CrossUtilWorkflowGenerator') as mock_gen:
                    mock_gen_instance = AsyncMock()
                    mock_gen_instance.generate_donor_hod_steps = AsyncMock(return_value=[])
                    mock_gen.return_value = mock_gen_instance

                    # Execute - SPG adds 300K to existing 200K
                    result = await spg_service.allocate_from_any_department(
                        request_id=mock_request.id,
                        account_id=mock_request.account_id,
                        project_allocations=[
                            {"aop_project_id": str(project_id), "allocated_amount": 300000}
                        ],
                        allocated_by=uuid4(),
                        allocated_by_role='spg'
                    )

        # Assertions
        assert result.success is True
        assert result.data['total_allocated'] == 300000.0  # This SPG allocation
        assert result.data['cumulative_allocated'] == 500000.0  # Total (HOD + SPG)
        assert result.data['allocation_complete'] is True
        assert mock_request.total_allocated == Decimal("500000")  # Cumulative
        assert mock_request.status == 'allocated'
