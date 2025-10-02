"""
Test Department Hierarchy Management

Tests the department hierarchy features including:
- Tree structure retrieval
- Children/descendants queries
- Moving departments
- Circular reference prevention
"""

import pytest
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from core_platform.services.core.department_service import DepartmentService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.core.department import Department


class TestDepartmentHierarchy:
    """Test department hierarchy management features."""

    @pytest.fixture
    def mock_session(self):
        """Create mock database session."""
        session = AsyncMock()
        session.execute = AsyncMock()
        session.flush = AsyncMock()
        session.commit = AsyncMock()
        return session

    @pytest.fixture
    def department_service(self, mock_session):
        """Create department service with mock session."""
        return DepartmentService(mock_session)

    @pytest.fixture
    def sample_departments(self):
        """Create sample department hierarchy."""
        # Root departments
        corporate = Department(
            id=uuid4(),
            name="Corporate",
            code="CORP",
            account_id=uuid4(),
            parent_id=None,
            is_active=True,
            created_at=datetime.now()
        )
        
        # Level 1 departments
        finance = Department(
            id=uuid4(),
            name="Finance",
            code="FIN",
            account_id=corporate.account_id,
            parent_id=corporate.id,
            is_active=True,
            created_at=datetime.now()
        )
        
        engineering = Department(
            id=uuid4(),
            name="Engineering",
            code="ENG",
            account_id=corporate.account_id,
            parent_id=corporate.id,
            is_active=True,
            created_at=datetime.now()
        )
        
        # Level 2 departments
        accounting = Department(
            id=uuid4(),
            name="Accounting",
            code="ACC",
            account_id=corporate.account_id,
            parent_id=finance.id,
            is_active=True,
            created_at=datetime.now()
        )
        
        frontend = Department(
            id=uuid4(),
            name="Frontend",
            code="FE",
            account_id=corporate.account_id,
            parent_id=engineering.id,
            is_active=True,
            created_at=datetime.now()
        )
        
        # Set children relationships
        corporate.children = [finance, engineering]
        finance.children = [accounting]
        engineering.children = [frontend]
        accounting.children = []
        frontend.children = []
        
        return {
            "corporate": corporate,
            "finance": finance,
            "engineering": engineering,
            "accounting": accounting,
            "frontend": frontend
        }

    @pytest.mark.asyncio
    async def test_get_department_tree_success(self, department_service, mock_session, sample_departments):
        """Test getting department hierarchy tree."""
        account_id = sample_departments["corporate"].account_id
        
        # Mock the database query
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_departments["corporate"]]
        mock_session.execute.return_value = mock_result
        
        # Call the service method
        result = await department_service.get_department_tree(
            account_id=account_id,
            parent_id=None,
            include_inactive=False
        )
        
        # Assert success
        assert result.success is True
        assert result.message == "Department tree retrieved successfully"
        assert len(result.data) == 1
        
        # Check tree structure
        root_node = result.data[0]
        assert root_node["name"] == "Corporate"
        assert root_node["level"] == 0
        assert root_node["has_children"] is True
        assert len(root_node["children"]) == 2

    @pytest.mark.asyncio
    async def test_get_department_tree_with_parent(self, department_service, mock_session, sample_departments):
        """Test getting department tree starting from specific parent."""
        finance_dept = sample_departments["finance"]
        
        # Mock the database query
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_departments["accounting"]]
        mock_session.execute.return_value = mock_result
        
        # Call the service method
        result = await department_service.get_department_tree(
            account_id=finance_dept.account_id,
            parent_id=finance_dept.id,
            include_inactive=False
        )
        
        # Assert success
        assert result.success is True
        assert len(result.data) == 1
        assert result.data[0]["name"] == "Accounting"

    @pytest.mark.asyncio
    async def test_get_department_children_immediate(self, department_service, mock_session, sample_departments):
        """Test getting immediate children of a department."""
        corporate = sample_departments["corporate"]
        
        # Mock parent lookup
        mock_parent_result = MagicMock()
        mock_parent_result.scalar_one_or_none.return_value = corporate
        
        # Mock children lookup
        mock_children_result = MagicMock()
        mock_children_result.scalars.return_value.all.return_value = [
            sample_departments["finance"],
            sample_departments["engineering"]
        ]
        
        mock_session.execute.side_effect = [mock_parent_result, mock_children_result]
        
        # Call the service method
        result = await department_service.get_department_children(
            department_id=corporate.id,
            account_id=corporate.account_id,
            include_inactive=False,
            recursive=False
        )
        
        # Assert success
        assert result.success is True
        assert result.message == "Department children retrieved successfully"
        assert len(result.data) == 2
        assert result.metadata["total_children"] == 2

    @pytest.mark.asyncio
    async def test_get_department_children_recursive(self, department_service, mock_session, sample_departments):
        """Test getting all descendants of a department recursively."""
        corporate = sample_departments["corporate"]
        
        # Mock parent lookup
        mock_parent_result = MagicMock()
        mock_parent_result.scalar_one_or_none.return_value = corporate
        mock_session.execute.return_value = mock_parent_result
        
        # Mock recursive calls - we need to patch the private method
        with patch.object(department_service, '_get_all_descendants') as mock_descendants:
            mock_descendants.return_value = [
                {"id": str(sample_departments["finance"].id), "name": "Finance", "level": 1},
                {"id": str(sample_departments["engineering"].id), "name": "Engineering", "level": 1},
                {"id": str(sample_departments["accounting"].id), "name": "Accounting", "level": 2},
                {"id": str(sample_departments["frontend"].id), "name": "Frontend", "level": 2}
            ]
            
            # Call the service method
            result = await department_service.get_department_children(
                department_id=corporate.id,
                account_id=corporate.account_id,
                include_inactive=False,
                recursive=True
            )
            
            # Assert success
            assert result.success is True
            assert result.message == "Department descendants retrieved successfully"
            assert len(result.data) == 4
            assert result.metadata["total_descendants"] == 4

    @pytest.mark.asyncio
    async def test_get_department_children_not_found(self, department_service, mock_session):
        """Test getting children when department doesn't exist."""
        # Mock parent lookup returning None
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        
        # Call the service method
        result = await department_service.get_department_children(
            department_id=uuid4(),
            account_id=uuid4(),
            include_inactive=False,
            recursive=False
        )
        
        # Assert failure
        assert result.success is False
        assert result.message == "Department not found"
        assert "DEPARTMENT_NOT_FOUND" in result.errors

    @pytest.mark.asyncio
    async def test_move_department_success(self, department_service, mock_session, sample_departments):
        """Test moving a department to a new parent."""
        accounting = sample_departments["accounting"]
        engineering = sample_departments["engineering"]
        
        # Mock department lookup
        mock_dept_result = MagicMock()
        mock_dept_result.scalar_one_or_none.return_value = accounting
        
        # Mock new parent lookup
        mock_parent_result = MagicMock()
        mock_parent_result.scalar_one_or_none.return_value = engineering
        
        mock_session.execute.side_effect = [mock_dept_result, mock_parent_result]
        
        # Mock circular reference check
        with patch.object(department_service, '_would_create_circular_reference') as mock_circular:
            mock_circular.return_value = False
            
            # Call the service method
            result = await department_service.move_department(
                department_id=accounting.id,
                new_parent_id=engineering.id,
                account_id=accounting.account_id,
                user_id=uuid4()
            )
            
            # Assert success
            assert result.success is True
            assert result.message == "Department moved successfully"
            assert result.data["old_parent_id"] == str(sample_departments["finance"].id)
            assert result.data["new_parent_id"] == str(engineering.id)

    @pytest.mark.asyncio
    async def test_move_department_to_root(self, department_service, mock_session, sample_departments):
        """Test moving a department to root level."""
        accounting = sample_departments["accounting"]
        
        # Mock department lookup
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = accounting
        mock_session.execute.return_value = mock_result
        
        # Call the service method (new_parent_id=None means root)
        result = await department_service.move_department(
            department_id=accounting.id,
            new_parent_id=None,
            account_id=accounting.account_id,
            user_id=uuid4()
        )
        
        # Assert success
        assert result.success is True
        assert result.message == "Department moved successfully"
        assert result.data["new_parent_id"] is None

    @pytest.mark.asyncio
    async def test_move_department_circular_reference(self, department_service, mock_session, sample_departments):
        """Test preventing circular reference when moving department."""
        corporate = sample_departments["corporate"]
        accounting = sample_departments["accounting"]
        
        # Mock department lookup
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = corporate
        mock_session.execute.return_value = mock_result
        
        # Mock circular reference check - accounting is descendant of corporate
        with patch.object(department_service, '_would_create_circular_reference') as mock_circular:
            mock_circular.return_value = True
            
            # Call the service method
            result = await department_service.move_department(
                department_id=corporate.id,
                new_parent_id=accounting.id,  # Try to make child the parent
                account_id=corporate.account_id,
                user_id=uuid4()
            )
            
            # Assert failure
            assert result.success is False
            assert result.message == "Cannot move department: would create circular reference"
            assert "CIRCULAR_REFERENCE" in result.errors

    @pytest.mark.asyncio
    async def test_move_department_self_parent(self, department_service, mock_session, sample_departments):
        """Test preventing department from being its own parent."""
        finance = sample_departments["finance"]
        
        # Mock department lookup
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = finance
        mock_session.execute.return_value = mock_result
        
        # Mock the check - should detect self-reference
        with patch.object(department_service, '_would_create_circular_reference') as mock_circular:
            mock_circular.return_value = True
            
            # Call the service method
            result = await department_service.move_department(
                department_id=finance.id,
                new_parent_id=finance.id,  # Try to be own parent
                account_id=finance.account_id,
                user_id=uuid4()
            )
            
            # Assert failure
            assert result.success is False
            assert "CIRCULAR_REFERENCE" in result.errors

    @pytest.mark.asyncio
    async def test_would_create_circular_reference(self, department_service, mock_session, sample_departments):
        """Test circular reference detection logic."""
        corporate = sample_departments["corporate"]
        accounting = sample_departments["accounting"]
        
        # Mock getting descendants
        with patch.object(department_service, '_get_all_descendants') as mock_descendants:
            # Accounting is a descendant of corporate
            mock_descendants.return_value = [
                {"id": str(sample_departments["finance"].id), "name": "Finance"},
                {"id": str(accounting.id), "name": "Accounting"}
            ]
            
            # Check if making accounting parent of corporate would create cycle
            result = await department_service._would_create_circular_reference(
                department_id=corporate.id,
                new_parent_id=accounting.id,
                account_id=corporate.account_id
            )
            
            assert result is True  # Would create circular reference

    @pytest.mark.asyncio
    async def test_build_department_node(self, department_service, sample_departments):
        """Test building department node with children."""
        corporate = sample_departments["corporate"]
        
        # Build node
        node = await department_service._build_department_node(
            department=corporate,
            include_inactive=False
        )
        
        # Assert node structure
        assert node["id"] == str(corporate.id)
        assert node["name"] == "Corporate"
        assert node["level"] == 0
        assert node["has_children"] is True
        assert len(node["children"]) == 2
        
        # Check children
        child_names = [child["name"] for child in node["children"]]
        assert "Finance" in child_names
        assert "Engineering" in child_names

    @pytest.mark.asyncio
    async def test_get_all_descendants(self, department_service, mock_session, sample_departments):
        """Test getting all descendants recursively."""
        corporate = sample_departments["corporate"]
        
        # Mock database queries for each level
        # First call - get immediate children
        mock_result1 = MagicMock()
        mock_result1.scalars.return_value.all.return_value = [
            sample_departments["finance"],
            sample_departments["engineering"]
        ]
        
        # Second call - get finance's children
        mock_result2 = MagicMock()
        mock_result2.scalars.return_value.all.return_value = [
            sample_departments["accounting"]
        ]
        
        # Third call - get engineering's children
        mock_result3 = MagicMock()
        mock_result3.scalars.return_value.all.return_value = [
            sample_departments["frontend"]
        ]
        
        # Fourth and fifth calls - leaf nodes have no children
        mock_result4 = MagicMock()
        mock_result4.scalars.return_value.all.return_value = []
        
        mock_session.execute.side_effect = [
            mock_result1, mock_result2, mock_result3, mock_result4, mock_result4
        ]
        
        # Get all descendants
        descendants = await department_service._get_all_descendants(
            department_id=corporate.id,
            account_id=corporate.account_id,
            include_inactive=False
        )
        
        # Assert we got all descendants
        assert len(descendants) == 4
        names = [d["name"] for d in descendants]
        assert "Finance" in names
        assert "Engineering" in names
        assert "Accounting" in names
        assert "Frontend" in names