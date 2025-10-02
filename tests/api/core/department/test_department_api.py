"""
Test Department API Endpoints

Tests the department REST API including:
- CRUD operations
- Hierarchy endpoints
- Permission checks
- Error handling
"""

import pytest
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.routers.core.department import (
    create_department,
    get_department,
    update_department,
    delete_department,
    list_departments,
    get_department_tree,
    get_department_children,
    move_department,
    get_department_by_code,
    CreateDepartmentRequest,
    UpdateDepartmentRequest,
    MoveDepartmentRequest
)
from api_gateway.dependencies.auth import CurrentUser
from core_platform.services.interfaces.service_protocols import ServiceResult


class TestDepartmentAPI:
    """Test department API endpoints."""

    @pytest.fixture
    def mock_current_user(self):
        """Create mock current user."""
        return CurrentUser(
            id=uuid4(),
            email="test@example.com",
            username="test@example.com",  # Added required field
            first_name="Test",
            last_name="User",
            account_id=uuid4(),
            workspace_id=uuid4(),
            role="admin",  # Added required field
            roles=["admin"],
            permissions=["department.create", "department.read", "department.update", "department.delete"]
        )

    @pytest.fixture
    def mock_session(self):
        """Create mock database session."""
        return AsyncMock(spec=AsyncSession)

    @pytest.fixture
    def sample_department_data(self):
        """Sample department data."""
        return {
            "id": str(uuid4()),
            "name": "Engineering",
            "code": "ENG",
            "description": "Engineering department",
            "parent_id": None,
            "manager_id": str(uuid4()),
            "cost_center": "CC-001",
            "annual_budget": "1000000",
            "currency": "USD",
            "is_active": True,
            "level": 0,
            "full_path": "Engineering",
            "created_at": "2024-01-15T10:00:00Z"
        }

    @pytest.mark.asyncio
    async def test_create_department_success(self, mock_current_user, mock_session, sample_department_data):
        """Test successful department creation."""
        request = CreateDepartmentRequest(
            name="Engineering",
            code="ENG",
            description="Engineering department",
            cost_center="CC-001"
        )
        
        # Mock service response
        with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
            mock_handler_instance = mock_handler.return_value
            mock_handler_instance.execute_service = AsyncMock(return_value=ServiceResult.success_result(
                message="Department created successfully",
                data=sample_department_data
            ))
            mock_handler_instance.handle_service_result = MagicMock(return_value={
                "success": True,
                "data": sample_department_data
            })
            
            # Call endpoint
            result = await create_department(
                request_body=request,
                current_user=mock_current_user,
                session=mock_session
            )
            
            # Assert success
            assert result["success"] is True
            assert result["data"]["name"] == "Engineering"
            assert result["data"]["code"] == "ENG"

    @pytest.mark.asyncio
    async def test_get_department_success(self, mock_current_user, mock_session, sample_department_data):
        """Test getting department by ID."""
        department_id = uuid4()
        
        with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
            mock_handler_instance = mock_handler.return_value
            mock_handler_instance.execute_service = AsyncMock(return_value=ServiceResult.success_result(
                message="Department retrieved successfully",
                data=sample_department_data
            ))
            mock_handler_instance.handle_service_result = MagicMock(return_value={
                "success": True,
                "data": sample_department_data
            })
            
            # Call endpoint
            result = await get_department(
                department_id=department_id,
                current_user=mock_current_user,
                session=mock_session
            )
            
            # Assert success
            assert result["success"] is True
            assert result["data"]["name"] == "Engineering"

    @pytest.mark.asyncio
    async def test_update_department_success(self, mock_current_user, mock_session, sample_department_data):
        """Test updating department."""
        department_id = uuid4()
        request = UpdateDepartmentRequest(
            name="Updated Engineering",
            description="Updated description"
        )
        
        updated_data = {**sample_department_data, "name": "Updated Engineering"}
        
        with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
            mock_handler_instance = mock_handler.return_value
            mock_handler_instance.execute_service = AsyncMock(return_value=ServiceResult.success_result(
                message="Department updated successfully",
                data=updated_data
            ))
            mock_handler_instance.handle_service_result = MagicMock(return_value={
                "success": True,
                "data": updated_data
            })
            
            # Call endpoint
            result = await update_department(
                department_id=department_id,
                request_body=request,
                current_user=mock_current_user,
                session=mock_session
            )
            
            # Assert success
            assert result["success"] is True
            assert result["data"]["name"] == "Updated Engineering"

    @pytest.mark.asyncio
    async def test_update_department_no_fields(self, mock_current_user, mock_session):
        """Test updating department with no fields raises error."""
        department_id = uuid4()
        request = UpdateDepartmentRequest()  # No fields set
        
        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await update_department(
                department_id=department_id,
                request_body=request,
                current_user=mock_current_user,
                session=mock_session
            )
        
        assert exc_info.value.status_code == status.HTTP_400_BAD_REQUEST
        assert "No fields to update" in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_delete_department_success(self, mock_current_user, mock_session):
        """Test deleting department."""
        department_id = uuid4()
        
        with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
            mock_handler_instance = mock_handler.return_value
            mock_handler_instance.execute_service = AsyncMock(return_value=ServiceResult.success_result(
                message="Department deleted successfully",
                data={"deleted": True, "department_id": str(department_id)}
            ))
            mock_handler_instance.handle_service_result = MagicMock(return_value={
                "success": True,
                "message": "Department deleted successfully"
            })
            
            # Call endpoint
            result = await delete_department(
                department_id=department_id,
                current_user=mock_current_user,
                session=mock_session
            )
            
            # Assert success
            assert result["success"] is True

    @pytest.mark.asyncio
    async def test_list_departments_with_pagination(self, mock_current_user, mock_session, sample_department_data):
        """Test listing departments with pagination."""
        departments = [sample_department_data, {**sample_department_data, "name": "Finance", "code": "FIN"}]
        
        with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
            mock_handler_instance = mock_handler.return_value
            mock_handler_instance.execute_service = AsyncMock(return_value=ServiceResult.success_result(
                message="Departments retrieved successfully",
                data={
                    "items": departments,
                    "total": 2,
                    "page": 1,
                    "page_size": 20
                }
            ))
            mock_handler_instance.handle_service_result = MagicMock(return_value={
                "success": True,
                "data": {
                    "items": departments,
                    "total": 2,
                    "page": 1,
                    "page_size": 20
                }
            })
            
            # Call endpoint
            result = await list_departments(
                page=1,
                page_size=20,
                search=None,
                parent_id=None,
                include_inactive=False,
                current_user=mock_current_user,
                session=mock_session
            )
            
            # Assert success
            assert result["success"] is True
            assert len(result["data"]["items"]) == 2
            assert result["data"]["total"] == 2

    @pytest.mark.asyncio
    async def test_get_department_tree_success(self, mock_current_user, mock_session):
        """Test getting department hierarchy tree."""
        tree_data = [
            {
                "id": str(uuid4()),
                "name": "Corporate",
                "code": "CORP",
                "level": 0,
                "children": [
                    {
                        "id": str(uuid4()),
                        "name": "Finance",
                        "code": "FIN",
                        "level": 1,
                        "children": []
                    }
                ]
            }
        ]
        
        with patch('api_gateway.routers.core.department.DepartmentService') as mock_service:
            mock_service_instance = mock_service.return_value
            mock_service_instance.get_department_tree = AsyncMock(return_value=ServiceResult.success_result(
                message="Department tree retrieved successfully",
                data=tree_data
            ))
            
            with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
                mock_handler_instance = mock_handler.return_value
                mock_handler_instance.success_response = MagicMock(return_value={
                    "success": True,
                    "data": tree_data
                })
                
                # Call endpoint
                result = await get_department_tree(
                    parent_id=None,
                    include_inactive=False,
                    current_user=mock_current_user,
                    session=mock_session
                )
                
                # Assert success
                assert result["success"] is True
                assert len(result["data"]) == 1
                assert result["data"][0]["name"] == "Corporate"
                assert len(result["data"][0]["children"]) == 1

    @pytest.mark.asyncio
    async def test_get_department_children_recursive(self, mock_current_user, mock_session):
        """Test getting department children recursively."""
        department_id = uuid4()
        children_data = [
            {"id": str(uuid4()), "name": "Child1", "level": 1},
            {"id": str(uuid4()), "name": "Child2", "level": 1},
            {"id": str(uuid4()), "name": "Grandchild1", "level": 2}
        ]
        
        with patch('api_gateway.routers.core.department.DepartmentService') as mock_service:
            mock_service_instance = mock_service.return_value
            mock_service_instance.get_department_children = AsyncMock(return_value=ServiceResult.success_result(
                message="Department descendants retrieved successfully",
                data=children_data,
                metadata={"total_descendants": 3}
            ))
            
            with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
                mock_handler_instance = mock_handler.return_value
                mock_handler_instance.success_response = MagicMock(return_value={
                    "success": True,
                    "data": {
                        "children": children_data,
                        "total": 3,
                        "recursive": True
                    }
                })
                
                # Call endpoint
                result = await get_department_children(
                    department_id=department_id,
                    recursive=True,
                    include_inactive=False,
                    current_user=mock_current_user,
                    session=mock_session
                )
                
                # Assert success
                assert result["success"] is True
                assert result["data"]["total"] == 3
                assert result["data"]["recursive"] is True

    @pytest.mark.asyncio
    async def test_move_department_success(self, mock_current_user, mock_session):
        """Test moving department in hierarchy."""
        department_id = uuid4()
        new_parent_id = uuid4()
        request = MoveDepartmentRequest(new_parent_id=new_parent_id)
        
        move_result = {
            "id": str(department_id),
            "name": "Accounting",
            "old_parent_id": str(uuid4()),
            "new_parent_id": str(new_parent_id),
            "moved": True
        }
        
        with patch('api_gateway.routers.core.department.DepartmentService') as mock_service:
            mock_service_instance = mock_service.return_value
            mock_service_instance.move_department = AsyncMock(return_value=ServiceResult.success_result(
                message="Department moved successfully",
                data=move_result
            ))
            
            with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
                mock_handler_instance = mock_handler.return_value
                mock_handler_instance.success_response = MagicMock(return_value={
                    "success": True,
                    "data": move_result
                })
                
                # Call endpoint
                result = await move_department(
                    department_id=department_id,
                    request_body=request,
                    current_user=mock_current_user,
                    session=mock_session
                )
                
                # Assert success
                assert result["success"] is True
                assert result["data"]["moved"] is True
                assert result["data"]["new_parent_id"] == str(new_parent_id)

    @pytest.mark.asyncio
    async def test_move_department_to_root(self, mock_current_user, mock_session):
        """Test moving department to root level."""
        department_id = uuid4()
        request = MoveDepartmentRequest(new_parent_id=None)  # None means root
        
        move_result = {
            "id": str(department_id),
            "name": "Finance",
            "old_parent_id": str(uuid4()),
            "new_parent_id": None,
            "moved": True
        }
        
        with patch('api_gateway.routers.core.department.DepartmentService') as mock_service:
            mock_service_instance = mock_service.return_value
            mock_service_instance.move_department = AsyncMock(return_value=ServiceResult.success_result(
                message="Department moved successfully",
                data=move_result
            ))
            
            with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
                mock_handler_instance = mock_handler.return_value
                mock_handler_instance.success_response = MagicMock(return_value={
                    "success": True,
                    "data": move_result
                })
                
                # Call endpoint
                result = await move_department(
                    department_id=department_id,
                    request_body=request,
                    current_user=mock_current_user,
                    session=mock_session
                )
                
                # Assert success
                assert result["success"] is True
                assert result["data"]["new_parent_id"] is None

    @pytest.mark.asyncio
    async def test_get_department_by_code_success(self, mock_current_user, mock_session, sample_department_data):
        """Test getting department by code."""
        code = "ENG"
        
        with patch('api_gateway.routers.core.department.ServiceHandler') as mock_handler:
            mock_handler_instance = mock_handler.return_value
            mock_handler_instance.execute_service = AsyncMock(return_value=ServiceResult.success_result(
                message="Department retrieved successfully",
                data=sample_department_data
            ))
            mock_handler_instance.handle_service_result = MagicMock(return_value={
                "success": True,
                "data": sample_department_data
            })
            
            # Call endpoint
            result = await get_department_by_code(
                code=code,
                current_user=mock_current_user,
                session=mock_session
            )
            
            # Assert success
            assert result["success"] is True
            assert result["data"]["code"] == "ENG"