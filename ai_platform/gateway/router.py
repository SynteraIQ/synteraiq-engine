"""
MCP Gateway Router - FastAPI endpoints for MCP Gateway
"""

from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .mcp_gateway import MCPGateway, MCPGatewayConfig

# Import authentication dependencies
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from api_gateway.dependencies.auth import CurrentUser, get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/mcp", tags=["mcp-gateway"])


# Request/Response Models
class MCPRequestModel(BaseModel):
    """MCP request model"""
    method: str
    params: dict
    request_id: Optional[str] = None


class MCPSamplingRequest(BaseModel):
    """MCP sampling/complete request"""
    messages: list[dict]
    locale: Optional[str] = None
    row_context: Optional[dict] = None


# Dependency to get MCP Gateway instance from app state
async def get_mcp_gateway(request: Request) -> MCPGateway:
    """
    Get MCP Gateway instance from app state.

    The gateway must be initialized during app startup using setup_mcp_gateway().
    """
    gateway = getattr(request.app.state, 'mcp_gateway', None)
    if gateway is None:
        raise HTTPException(
            status_code=500,
            detail="MCP Gateway not initialized. Use setup_mcp_gateway() in app startup."
        )
    return gateway


# MCP Gateway instance (set during app startup)
_gateway_instance: Optional[MCPGateway] = None


def setup_mcp_gateway(
    unified_agent,
    tool_registry,
    config: Optional[MCPGatewayConfig] = None
) -> MCPGateway:
    """
    Setup MCP Gateway instance.
    
    Call this during FastAPI app startup.
    
    Args:
        unified_agent: UnifiedAgent instance
        tool_registry: ToolRegistry instance
        config: Optional gateway configuration
        
    Returns:
        Configured MCP Gateway instance
    """
    global _gateway_instance
    _gateway_instance = MCPGateway(
        unified_agent=unified_agent,
        tool_registry=tool_registry,
        config=config
    )
    return _gateway_instance


async def get_gateway() -> MCPGateway:
    """Get gateway instance"""
    if _gateway_instance is None:
        raise HTTPException(
            status_code=500,
            detail="MCP Gateway not initialized"
        )
    return _gateway_instance


# WebSocket endpoint
@router.websocket("/ws")
async def mcp_websocket(
    websocket: WebSocket,
    token: Optional[str] = None,  # Token from query parameter for WebSocket auth
):
    """
    WebSocket endpoint for MCP protocol.

    Authentication: Pass token as query parameter: /api/v1/mcp/ws?token=YOUR_JWT_TOKEN

    Supports full MCP protocol including:
    - tools/list
    - tools/call
    - resources/list
    - sampling/complete (streaming)
    """
    # Get gateway from app state
    gateway = getattr(websocket.app.state, 'mcp_gateway', None)
    if gateway is None:
        await websocket.close(code=1011, reason="MCP Gateway not initialized")
        return

    # Authenticate using token from query parameter
    if not token:
        await websocket.close(code=1008, reason="Authentication required. Provide token as query parameter.")
        return

    try:
        from core_platform.services.token_service import decode_token
        payload = decode_token(token)

        if not payload or not payload.get("sub") or not payload.get("account_id"):
            await websocket.close(code=1008, reason="Invalid authentication token")
            return

        user_id = UUID(payload.get("sub") or payload.get("user_id"))
        account_id = UUID(payload["account_id"])

    except Exception as e:
        logger.error(f"WebSocket authentication failed: {e}")
        await websocket.close(code=1008, reason="Authentication failed")
        return

    # Handle WebSocket connection
    await gateway.handle_websocket(websocket, user_id, account_id)


# HTTP Streaming endpoint (SSE)
@router.post("/stream")
async def mcp_stream(
    mcp_request: MCPRequestModel,
    current_user: CurrentUser = Depends(get_current_user),
    gateway: MCPGateway = Depends(get_mcp_gateway),
):
    """
    HTTP streaming endpoint for MCP protocol (Server-Sent Events).

    Requires authentication via Bearer token in Authorization header.

    Example request:
    {
        "method": "sampling/complete",
        "params": {
            "messages": [{"role": "user", "content": [{"type": "text", "text": "Hello"}]}]
        }
    }
    """
    return await gateway.handle_http_stream(
        request_data={
            "method": mcp_request.method,
            "params": mcp_request.params,
            "request_id": mcp_request.request_id or "stream_req"
        },
        user_id=current_user.id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )


# HTTP JSON endpoint (non-streaming)
@router.post("/json")
async def mcp_json(
    mcp_request: MCPRequestModel,
    current_user: CurrentUser = Depends(get_current_user),
    gateway: MCPGateway = Depends(get_mcp_gateway),
):
    """
    HTTP JSON endpoint for MCP protocol (non-streaming).

    Requires authentication via Bearer token in Authorization header.

    Example request:
    {
        "method": "tools/list",
        "params": {}
    }
    """
    return await gateway.handle_http_json(
        request_data={
            "method": mcp_request.method,
            "params": mcp_request.params,
            "request_id": mcp_request.request_id or "json_req"
        },
        user_id=current_user.id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )


# Convenience endpoints
@router.get("/tools")
async def list_tools(
    current_user: CurrentUser = Depends(get_current_user),
    gateway: MCPGateway = Depends(get_mcp_gateway),
):
    """
    List all available MCP tools.

    Requires authentication via Bearer token in Authorization header.
    """
    request_data = {
        "method": "tools/list",
        "params": {},
        "request_id": "list_tools"
    }

    return await gateway.handle_http_json(
        request_data=request_data,
        user_id=current_user.id,
        account_id=current_user.account_id
    )


@router.post("/chat")
async def chat(
    chat_request: MCPSamplingRequest,
    stream: bool = False,
    current_user: CurrentUser = Depends(get_current_user),
    gateway: MCPGateway = Depends(get_mcp_gateway),
):
    """
    Chat endpoint (convenience wrapper around sampling/complete).

    Requires authentication via Bearer token in Authorization header.

    Example request:
    {
        "messages": [{"role": "user", "content": [{"type": "text", "text": "Hello"}]}],
        "locale": "en-US"
    }
    """
    request_data = {
        "method": "sampling/complete",
        "params": {
            "messages": chat_request.messages,
            "locale": chat_request.locale or current_user.locale,
            "row_context": chat_request.row_context
        },
        "request_id": "chat_req"
    }

    if stream:
        return await gateway.handle_http_stream(
            request_data=request_data,
            user_id=current_user.id,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id
        )
    else:
        return await gateway.handle_http_json(
            request_data=request_data,
            user_id=current_user.id,
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id
        )

