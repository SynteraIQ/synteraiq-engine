"""
Test fiscal year filtering for AOP projects.
"""
import pytest
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from core_platform.services.finance.capex.aop_project_service import AOPProjectService
from core_platform.entities.finance.capex.aop_project import AOPProject, AOPProjectYear
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository


class TestFiscalYearFilter:
    """Test suite for fiscal year filtering in AOP projects."""
    
    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        session = AsyncMock()
        return session
    
    @pytest.fixture
    def aop_service(self, mock_session):
        """Create an AOP project service instance."""
        service = AOPProjectService(mock_session)
        service._project_repo = AsyncMock(spec=AOPProjectRepository)
        service._year_repo = AsyncMock()
        service._upload_repo = AsyncMock()
        return service
    
    @pytest.fixture
    def sample_projects(self):
        """Create sample AOP projects with different fiscal years."""
        projects = []
        
        # Project 1: Has FY 2024 and 2025
        project1 = Mock(spec=AOPProject)
        project1.id = uuid4()
        project1.project_no = "PRJ001"
        project1.name = "Project Alpha"
        project1.department = "IT"
        project1.status = "active"
        
        year1_2024 = Mock(spec=AOPProjectYear)
        year1_2024.fiscal_year = 2024
        year1_2024.planned = Decimal("100000")
        
        year1_2025 = Mock(spec=AOPProjectYear)
        year1_2025.fiscal_year = 2025
        year1_2025.planned = Decimal("150000")
        
        project1.years = [year1_2024, year1_2025]
        projects.append(project1)
        
        # Project 2: Has only FY 2024
        project2 = Mock(spec=AOPProject)
        project2.id = uuid4()
        project2.project_no = "PRJ002"
        project2.name = "Project Beta"
        project2.department = "Finance"
        project2.status = "active"
        
        year2_2024 = Mock(spec=AOPProjectYear)
        year2_2024.fiscal_year = 2024
        year2_2024.planned = Decimal("200000")
        
        project2.years = [year2_2024]
        projects.append(project2)
        
        # Project 3: Has only FY 2025
        project3 = Mock(spec=AOPProject)
        project3.id = uuid4()
        project3.project_no = "PRJ003"
        project3.name = "Project Gamma"
        project3.department = "HR"
        project3.status = "active"
        
        year3_2025 = Mock(spec=AOPProjectYear)
        year3_2025.fiscal_year = 2025
        year3_2025.planned = Decimal("300000")
        
        project3.years = [year3_2025]
        projects.append(project3)
        
        return projects
    
    @pytest.mark.asyncio
    async def test_list_projects_with_fiscal_year_filter(self, aop_service):
        """Test listing projects with fiscal year filter."""
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Mock repository to return filtered projects
        aop_service._project_repo.list_by_account.return_value = [
            Mock(id=uuid4(), project_no="PRJ001", fiscal_year=2024),
            Mock(id=uuid4(), project_no="PRJ002", fiscal_year=2024)
        ]
        aop_service._project_repo.count_by_account.return_value = 2
        
        # Call list_projects with fiscal year filter
        result = await aop_service.list_projects(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=2024
        )
        
        # Assertions
        assert result.success
        assert len(result.data['items']) == 2
        
        # Verify repository was called with fiscal_year parameter
        aop_service._project_repo.list_by_account.assert_called_once()
        call_args = aop_service._project_repo.list_by_account.call_args[1]
        assert call_args['fiscal_year'] == 2024
    
    @pytest.mark.asyncio
    async def test_list_projects_without_fiscal_year_filter(self, aop_service):
        """Test listing projects without fiscal year filter returns all projects."""
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Mock repository to return all projects
        aop_service._project_repo.list_by_account.return_value = [
            Mock(id=uuid4(), project_no="PRJ001"),
            Mock(id=uuid4(), project_no="PRJ002"),
            Mock(id=uuid4(), project_no="PRJ003")
        ]
        aop_service._project_repo.count_by_account.return_value = 3
        
        # Call list_projects without fiscal year filter
        result = await aop_service.list_projects(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=None
        )
        
        # Assertions
        assert result.success
        assert len(result.data['items']) == 3
        
        # Verify repository was called without fiscal_year parameter
        aop_service._project_repo.list_by_account.assert_called_once()
        call_args = aop_service._project_repo.list_by_account.call_args[1]
        assert call_args['fiscal_year'] is None
    
    @pytest.mark.asyncio
    async def test_fiscal_year_filter_with_other_filters(self, aop_service):
        """Test fiscal year filter works with other filters."""
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Mock repository
        aop_service._project_repo.list_by_account.return_value = [
            Mock(id=uuid4(), project_no="PRJ001", department="IT", status="active")
        ]
        aop_service._project_repo.count_by_account.return_value = 1
        
        # Call with multiple filters
        result = await aop_service.list_projects(
            account_id=account_id,
            workspace_id=workspace_id,
            department="IT",
            status="active",
            fiscal_year=2024,
            search="Project"
        )
        
        # Assertions
        assert result.success
        
        # Verify all filters were passed to repository
        call_args = aop_service._project_repo.list_by_account.call_args[1]
        assert call_args['dept_id'] == "IT"  # department becomes dept_id
        assert call_args['status'] == "active"
        assert call_args['fiscal_year'] == 2024
        assert call_args['search'] == "Project"
    
    @pytest.mark.asyncio
    async def test_repository_fiscal_year_query(self):
        """Test the repository level fiscal year filtering SQL query."""
        from sqlalchemy import select, and_
        from sqlalchemy.orm import selectinload
        
        # This tests the actual SQL query construction
        mock_session = AsyncMock()
        repo = AOPProjectRepository(mock_session)
        
        # Mock execute to return empty result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result
        
        # Call list_by_account with fiscal_year
        await repo.list_by_account(
            account_id=uuid4(),
            fiscal_year=2024
        )
        
        # Verify the query was executed
        mock_session.execute.assert_called_once()
        
        # Get the statement that was executed
        stmt = mock_session.execute.call_args[0][0]
        
        # Convert to string to check it contains the fiscal year join
        stmt_str = str(stmt)
        
        # The query should contain join with AOPProjectYear and fiscal_year filter
        # Note: This is a simplified check as the actual SQL would be more complex
        assert "aop_project_years" in stmt_str.lower() or "aopprojectyear" in stmt_str.lower()
    
    @pytest.mark.asyncio
    async def test_fiscal_year_filter_pagination(self, aop_service):
        """Test fiscal year filter works correctly with pagination."""
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Mock repository to return paginated results
        aop_service._project_repo.list_by_account.return_value = [
            Mock(id=uuid4(), project_no=f"PRJ{i:03d}") for i in range(1, 11)
        ]
        aop_service._project_repo.count_by_account.return_value = 25  # Total count
        
        # Call with pagination
        result = await aop_service.list_projects(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=2024,
            page=2,
            page_size=10
        )
        
        # Assertions
        assert result.success
        assert len(result.data['items']) == 10
        assert result.data['total'] == 25
        assert result.metadata['total_pages'] == 3
        
        # Verify offset and limit were passed correctly
        call_args = aop_service._project_repo.list_by_account.call_args[1]
        assert call_args['offset'] == 10  # page 2 with size 10
        assert call_args['limit'] == 10
    
    @pytest.mark.asyncio
    async def test_fiscal_year_filter_empty_result(self, aop_service):
        """Test fiscal year filter when no projects match."""
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Mock repository to return empty list
        aop_service._project_repo.list_by_account.return_value = []
        aop_service._project_repo.count_by_account.return_value = 0
        
        # Call with fiscal year that has no projects
        result = await aop_service.list_projects(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=2030  # Future year with no projects
        )
        
        # Assertions
        assert result.success
        assert len(result.data['items']) == 0
        assert result.data['total'] == 0
        assert result.metadata['filters']['fiscal_year'] == 2030
    
    @pytest.mark.asyncio
    async def test_fiscal_year_filter_error_handling(self, aop_service):
        """Test error handling in fiscal year filtering."""
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Mock repository to raise an exception
        aop_service._project_repo.list_by_account.side_effect = Exception("Database connection error")
        
        # Call should handle the exception
        result = await aop_service.list_projects(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=2024
        )
        
        # Assertions
        assert not result.success
        assert "Failed to list AOP projects" in result.message
        assert "Database connection error" in str(result.errors)
    
    @pytest.mark.asyncio
    async def test_fiscal_year_metadata_in_response(self, aop_service):
        """Test that fiscal year filter is included in response metadata."""
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Mock repository
        aop_service._project_repo.list_by_account.return_value = []
        aop_service._project_repo.count_by_account.return_value = 0
        
        # Call with fiscal year
        result = await aop_service.list_projects(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=2024,
            department="IT",
            status="active"
        )
        
        # Assertions
        assert result.success
        assert result.metadata['filters']['fiscal_year'] == 2024
        assert result.metadata['filters']['department'] == "IT"
        assert result.metadata['filters']['status'] == "active"