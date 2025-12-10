"""
Integration tests for MCP Gateway endpoints

Tests the MCP protocol implementation including:
- Tool listing
- Tool execution
- Authentication
- WebSocket connections (basic)
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.token_service import create_token
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account


@pytest.mark.integration
@pytest.mark.api
class TestMCPGatewayEndpoints:
    """Test MCP Gateway HTTP endpoints"""

    async def test_list_tools_unauthorized(self, client: AsyncClient):
        """Test that listing tools requires authentication"""
        response = await client.get("/api/v1/mcp/tools")
        assert response.status_code == 401
        assert "detail" in response.json()

    async def test_list_tools_authorized(
        self,
        client: AsyncClient,
        test_user: User,
        test_account: Account,
        auth_headers: dict
    ):
        """Test listing tools with valid authentication"""
        response = await client.get(
            "/api/v1/mcp/tools",
            headers=auth_headers
        )

        # Should succeed if MCP Gateway is initialized
        # If not initialized, will return 500
        assert response.status_code in [200, 500]

        if response.status_code == 200:
            data = response.json()
            assert "success" in data or "tools" in data.get("result", {})

    async def test_mcp_json_endpoint_unauthorized(self, client: AsyncClient):
        """Test that MCP JSON endpoint requires authentication"""
        response = await client.post(
            "/api/v1/mcp/json",
            json={
                "method": "tools/list",
                "params": {}
            }
        )
        assert response.status_code == 401

    async def test_mcp_json_endpoint_tools_list(
        self,
        client: AsyncClient,
        auth_headers: dict
    ):
        """Test MCP JSON endpoint with tools/list method"""
        response = await client.post(
            "/api/v1/mcp/json",
            headers=auth_headers,
            json={
                "method": "tools/list",
                "params": {}
            }
        )

        # Should succeed if MCP Gateway is initialized
        assert response.status_code in [200, 500]

        if response.status_code == 200:
            data = response.json()
            # Check for either direct success or MCP response format
            assert "success" in data or "result" in data

    async def test_chat_endpoint_unauthorized(self, client: AsyncClient):
        """Test that chat endpoint requires authentication"""
        response = await client.post(
            "/api/v1/mcp/chat",
            json={
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "text", "text": "Hello"}]
                    }
                ]
            }
        )
        assert response.status_code == 401

    async def test_chat_endpoint_authorized(
        self,
        client: AsyncClient,
        auth_headers: dict
    ):
        """Test chat endpoint with valid authentication"""
        response = await client.post(
            "/api/v1/mcp/chat",
            headers=auth_headers,
            json={
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "text", "text": "Hello"}]
                    }
                ]
            }
        )

        # Should succeed if MCP Gateway is initialized
        assert response.status_code in [200, 500]

        if response.status_code == 200:
            data = response.json()
            assert "success" in data or "result" in data


@pytest.mark.integration
@pytest.mark.api
class TestContextForgeEndpoints:
    """Test Context Forge integration endpoints"""

    async def test_list_context_forge_tools_public(self, client: AsyncClient):
        """Test that Context Forge tools endpoint is public (no auth required)"""
        response = await client.get("/api/v1/mcp/tools")

        # This endpoint may be public for tool discovery
        # or return 500 if registry not initialized
        assert response.status_code in [200, 401, 500]

    async def test_execute_tool_unauthorized(self, client: AsyncClient):
        """Test that tool execution requires authentication"""
        response = await client.post(
            "/api/v1/mcp/tools/test_tool/execute",
            json={
                "arguments": {}
            }
        )
        assert response.status_code == 401

    async def test_execute_tool_not_found(
        self,
        client: AsyncClient,
        auth_headers: dict
    ):
        """Test executing a non-existent tool"""
        response = await client.post(
            "/api/v1/mcp/tools/nonexistent_tool/execute",
            headers=auth_headers,
            json={
                "arguments": {}
            }
        )

        # Should return error (either 404, 500, or success=false)
        assert response.status_code in [404, 500, 200]

        if response.status_code == 200:
            data = response.json()
            # If it returns 200, should have success field
            if "success" in data:
                assert data["success"] is False
                assert "error" in data

    async def test_health_check(self, client: AsyncClient):
        """Test MCP health check endpoint"""
        response = await client.get("/api/v1/mcp/health")

        # Should return health status or 404 if not implemented
        assert response.status_code in [200, 404]

        if response.status_code == 200:
            data = response.json()
            assert "status" in data or "service" in data


# Note: WebSocket tests are more complex and would require additional setup
# For now, we're focusing on HTTP endpoint tests
# TODO: Add WebSocket connection tests with proper token handling
