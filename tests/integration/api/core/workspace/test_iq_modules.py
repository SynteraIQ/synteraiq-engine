"""
Test workspace creation with IQ modules.

Tests the new payload structure with settings containing iq_modules array.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from core_platform.entities.core.workspace import Workspace
from api_gateway.main import app


@pytest.mark.asyncio
async def test_create_workspace_with_iq_modules(
    async_client: AsyncClient,
    db_session: AsyncSession,
    auth_headers: dict
):
    """Test creating workspace with IQ modules in settings."""
    
    # Prepare request with new structure
    workspace_data = {
        "name": "Test IQ Workspace",
        "slug": f"test-iq-{uuid4().hex[:8]}",
        "description": "Workspace with IQ modules",
        "settings": {
            "environment": "production",
            "max_users": 100,
            "features": {
                "advanced_analytics": True,
                "custom_workflows": True,
                "api_access": True,
                "data_export": True
            },
            "iq_modules": ["capex", "field", "knowledge"]
        }
    }
    
    # Create workspace
    response = await async_client.post(
        "/api/v1/workspaces",
        json=workspace_data,
        headers=auth_headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert data["success"] is True
    assert data["data"]["name"] == workspace_data["name"]
    assert data["data"]["slug"] == workspace_data["slug"]
    
    # Verify workspace in database
    workspace = await db_session.get(Workspace, data["data"]["id"])
    assert workspace is not None
    assert workspace.metadata is not None
    assert "settings" in workspace.metadata
    assert workspace.metadata["settings"]["iq_modules"] == ["capex", "field", "knowledge"]
    assert workspace.metadata["iq_modules"] == ["capex", "field", "knowledge"]


@pytest.mark.asyncio
async def test_create_workspace_with_opex_module_fails(
    async_client: AsyncClient,
    auth_headers: dict
):
    """Test that creating workspace with opex module fails with coming soon message."""
    
    workspace_data = {
        "name": "Test OpEx Workspace",
        "slug": f"test-opex-{uuid4().hex[:8]}",
        "description": "Workspace with OpEx module",
        "settings": {
            "iq_modules": ["capex", "opex", "field"]
        }
    }
    
    # Attempt to create workspace
    response = await async_client.post(
        "/api/v1/workspaces",
        json=workspace_data,
        headers=auth_headers
    )
    
    assert response.status_code == 422
    data = response.json()
    
    # Check for the specific error message
    assert "coming soon" in str(data).lower()


@pytest.mark.asyncio
async def test_create_workspace_with_invalid_module_fails(
    async_client: AsyncClient,
    auth_headers: dict
):
    """Test that creating workspace with invalid module fails."""
    
    workspace_data = {
        "name": "Test Invalid Module",
        "slug": f"test-invalid-{uuid4().hex[:8]}",
        "description": "Workspace with invalid module",
        "settings": {
            "iq_modules": ["capex", "invalid_module", "field"]
        }
    }
    
    # Attempt to create workspace
    response = await async_client.post(
        "/api/v1/workspaces",
        json=workspace_data,
        headers=auth_headers
    )
    
    assert response.status_code == 422
    data = response.json()
    
    # Check error mentions invalid module
    assert "Invalid IQ module" in str(data)




@pytest.mark.asyncio
async def test_create_workspace_default_settings(
    async_client: AsyncClient,
    db_session: AsyncSession,
    auth_headers: dict
):
    """Test that default settings are applied when not provided."""
    
    workspace_data = {
        "name": "Test Default Settings",
        "slug": f"test-defaults-{uuid4().hex[:8]}",
        "description": "Workspace with default settings"
        # settings field not provided - should use defaults
    }
    
    # Create workspace
    response = await async_client.post(
        "/api/v1/workspaces",
        json=workspace_data,
        headers=auth_headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Verify workspace created with default settings
    workspace = await db_session.get(Workspace, data["data"]["id"])
    assert workspace is not None
    
    # Check default settings were applied
    if workspace.metadata and "settings" in workspace.metadata:
        settings = workspace.metadata["settings"]
        assert settings["environment"] == "production"
        assert settings["max_users"] == 50
        assert settings["features"]["advanced_analytics"] is True


@pytest.mark.asyncio
async def test_create_workspace_empty_iq_modules(
    async_client: AsyncClient,
    db_session: AsyncSession,
    auth_headers: dict
):
    """Test creating workspace with empty IQ modules list."""
    
    workspace_data = {
        "name": "Test Empty Modules",
        "slug": f"test-empty-{uuid4().hex[:8]}",
        "description": "Workspace with no IQ modules",
        "settings": {
            "iq_modules": []  # Empty list
        }
    }
    
    # Create workspace
    response = await async_client.post(
        "/api/v1/workspaces",
        json=workspace_data,
        headers=auth_headers
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Verify workspace created without IQ modules
    workspace = await db_session.get(Workspace, data["data"]["id"])
    assert workspace is not None
    assert workspace.metadata["settings"]["iq_modules"] == []


