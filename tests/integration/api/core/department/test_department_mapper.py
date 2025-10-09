"""
Test Department Mapper

Tests the department mapper transformation functions.
"""

import pytest
from uuid import uuid4

from api_gateway.mappers.core.department import DepartmentMapper


class TestDepartmentMapper:
    """Test department mapper transformations."""

    @pytest.fixture
    def sample_department_data(self):
        """Sample department data from service."""
        return {
            "id": str(uuid4()),
            "name": "Engineering",
            "code": "ENG",
            "description": "Engineering department",
            "parent_id": str(uuid4()),
            "manager_id": str(uuid4()),
            "cost_center": "CC-001",
            "annual_budget": "1000000",
            "currency": "USD",
            "email": "eng@company.com",
            "phone": "+1234567890",
            "location": "Building A",
            "level": 1,
            "full_path": "Corporate > Engineering",
            "is_active": True,
            "created_at": "2024-01-15T10:00:00Z",
            "updated_at": "2024-01-16T10:00:00Z"
        }

    @pytest.fixture
    def sample_tree_node(self):
        """Sample department tree node."""
        return {
            "id": str(uuid4()),
            "name": "Corporate",
            "code": "CORP",
            "description": "Corporate headquarters",
            "parent_id": None,
            "manager_id": str(uuid4()),
            "cost_center": "CC-000",
            "level": 0,
            "full_path": "Corporate",
            "is_active": True,
            "has_children": True,
            "children": [
                {
                    "id": str(uuid4()),
                    "name": "Finance",
                    "code": "FIN",
                    "description": "Finance department",
                    "parent_id": str(uuid4()),
                    "manager_id": str(uuid4()),
                    "cost_center": "CC-002",
                    "level": 1,
                    "full_path": "Corporate > Finance",
                    "is_active": True,
                    "has_children": False,
                    "children": [],
                    "created_at": "2024-01-15T11:00:00Z"
                }
            ],
            "created_at": "2024-01-15T09:00:00Z"
        }

    def test_to_department_response(self, sample_department_data):
        """Test transforming department data to response."""
        result = DepartmentMapper.to_department_response(sample_department_data)
        
        assert result["id"] == sample_department_data["id"]
        assert result["name"] == "Engineering"
        assert result["code"] == "ENG"
        assert result["description"] == "Engineering department"
        assert result["parent_id"] == sample_department_data["parent_id"]
        assert result["manager_id"] == sample_department_data["manager_id"]
        assert result["cost_center"] == "CC-001"
        assert result["annual_budget"] == "1000000"
        assert result["currency"] == "USD"
        assert result["email"] == "eng@company.com"
        assert result["phone"] == "+1234567890"
        assert result["location"] == "Building A"
        assert result["level"] == 1
        assert result["full_path"] == "Corporate > Engineering"
        assert result["is_active"] is True
        assert result["created_at"] == "2024-01-15T10:00:00Z"
        assert result["updated_at"] == "2024-01-16T10:00:00Z"

    def test_to_department_response_with_none(self):
        """Test transforming None returns None."""
        result = DepartmentMapper.to_department_response(None)
        assert result is None

    def test_to_department_response_with_missing_fields(self):
        """Test transforming with missing optional fields."""
        minimal_data = {
            "id": str(uuid4()),
            "name": "Test Dept",
            "code": "TEST"
        }
        
        result = DepartmentMapper.to_department_response(minimal_data)
        
        assert result["id"] == minimal_data["id"]
        assert result["name"] == "Test Dept"
        assert result["code"] == "TEST"
        assert result["currency"] == "USD"  # Default value
        assert result["is_active"] is True  # Default value
        assert result["level"] == 0  # Default value

    def test_to_tree_node_response(self, sample_tree_node):
        """Test transforming tree node to response."""
        result = DepartmentMapper.to_tree_node_response(sample_tree_node)
        
        assert result["id"] == sample_tree_node["id"]
        assert result["name"] == "Corporate"
        assert result["code"] == "CORP"
        assert result["level"] == 0
        assert result["parent_id"] is None
        assert result["has_children"] is True
        assert len(result["children"]) == 1
        
        # Check child node
        child = result["children"][0]
        assert child["name"] == "Finance"
        assert child["code"] == "FIN"
        assert child["level"] == 1
        assert child["has_children"] is False

    def test_to_tree_node_response_recursive(self, sample_tree_node):
        """Test tree node transformation is recursive."""
        result = DepartmentMapper.to_tree_node_response(sample_tree_node)
        
        # Check that children are also transformed
        assert len(result["children"]) == 1
        child = result["children"][0]
        assert "id" in child
        assert "name" in child
        assert "children" in child
        assert isinstance(child["children"], list)

    def test_to_list_response(self, sample_department_data):
        """Test transforming list of departments."""
        departments = [
            sample_department_data,
            {**sample_department_data, "name": "Finance", "code": "FIN"},
            {**sample_department_data, "name": "Marketing", "code": "MKT"}
        ]
        
        result = DepartmentMapper.to_list_response(departments)
        
        assert len(result) == 3
        assert result[0]["name"] == "Engineering"
        assert result[1]["name"] == "Finance"
        assert result[2]["name"] == "Marketing"

    def test_to_list_response_filters_none(self, sample_department_data):
        """Test list transformation filters out None values."""
        departments = [
            sample_department_data,
            None,
            {**sample_department_data, "name": "Finance", "code": "FIN"}
        ]
        
        result = DepartmentMapper.to_list_response(departments)
        
        assert len(result) == 2
        assert result[0]["name"] == "Engineering"
        assert result[1]["name"] == "Finance"

    def test_to_tree_response(self, sample_tree_node):
        """Test transforming tree to response."""
        tree_data = [
            sample_tree_node,
            {
                **sample_tree_node,
                "id": str(uuid4()),
                "name": "Operations",
                "code": "OPS",
                "children": []
            }
        ]
        
        result = DepartmentMapper.to_tree_response(tree_data)
        
        assert len(result) == 2
        assert result[0]["name"] == "Corporate"
        assert result[1]["name"] == "Operations"
        assert len(result[0]["children"]) == 1

    def test_to_move_response(self):
        """Test transforming move result to response."""
        move_data = {
            "id": str(uuid4()),
            "name": "Accounting",
            "code": "ACC",
            "old_parent_id": str(uuid4()),
            "new_parent_id": str(uuid4()),
            "level": 2,
            "full_path": "Corporate > Engineering > Accounting"
        }
        
        result = DepartmentMapper.to_move_response(move_data)
        
        assert result["id"] == move_data["id"]
        assert result["name"] == "Accounting"
        assert result["code"] == "ACC"
        assert result["old_parent_id"] == move_data["old_parent_id"]
        assert result["new_parent_id"] == move_data["new_parent_id"]
        assert result["level"] == 2
        assert result["full_path"] == "Corporate > Engineering > Accounting"
        assert result["moved"] is True

    def test_to_move_response_to_root(self):
        """Test move response when moving to root."""
        move_data = {
            "id": str(uuid4()),
            "name": "Finance",
            "code": "FIN",
            "old_parent_id": str(uuid4()),
            "new_parent_id": None,  # Moved to root
            "level": 0,
            "full_path": "Finance"
        }
        
        result = DepartmentMapper.to_move_response(move_data)
        
        assert result["old_parent_id"] == move_data["old_parent_id"]
        assert result["new_parent_id"] is None
        assert result["level"] == 0
        assert result["moved"] is True

    def test_to_children_response(self, sample_department_data):
        """Test transforming children to response."""
        children_data = [
            sample_department_data,
            {**sample_department_data, "name": "Frontend", "code": "FE"},
            {**sample_department_data, "name": "Backend", "code": "BE"}
        ]
        
        result = DepartmentMapper.to_children_response(children_data, recursive=False)
        
        assert "children" in result
        assert "total" in result
        assert "recursive" in result
        assert len(result["children"]) == 3
        assert result["total"] == 3
        assert result["recursive"] is False

    def test_to_children_response_recursive(self, sample_department_data):
        """Test children response with recursive flag."""
        children_data = [
            sample_department_data,
            {**sample_department_data, "name": "Child1", "level": 2},
            {**sample_department_data, "name": "Grandchild1", "level": 3}
        ]
        
        result = DepartmentMapper.to_children_response(children_data, recursive=True)
        
        assert result["total"] == 3
        assert result["recursive"] is True
        assert len(result["children"]) == 3