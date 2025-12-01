"""
MCP Gateway - Protocol bridge between HTTP/WebSocket and MCP Server

This gateway:
- Handles HTTP/WebSocket connections from frontend
- Translates requests to MCP protocol format
- Routes to MCP Server
- Streams responses back to clients
- Manages connections, rate limiting, and authentication
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from ai_platform.agents.unified_agent import UnifiedAgent
from ai_platform.agents.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


@dataclass
class MCPGatewayConfig:
    """Configuration for MCP Gateway"""
    max_connections: int = 100
    connection_timeout: int = 300  # seconds
    rate_limit_per_user: int = 100  # requests per minute
    enable_streaming: bool = True
    enable_caching: bool = True


@dataclass
class MCPRequest:
    """Standardized MCP request format"""
    method: str  # "tools/call", "resources/list", "sampling/complete", etc.
    params: Dict[str, Any]
    request_id: str
    user_id: UUID
    account_id: UUID
    workspace_id: Optional[UUID] = None


@dataclass
class MCPResponse:
    """Standardized MCP response format"""
    request_id: str
    success: bool
    result: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, Any]] = None


class MCPGateway:
    """
    MCP Gateway - Bridge between HTTP/WebSocket and MCP Server
    
    Responsibilities:
    - Protocol translation (HTTP/WebSocket ↔ MCP)
    - Connection management
    - Rate limiting per user
    - Authentication/authorization
    - Request routing to MCP Server
    - Response streaming
    """
    
    def __init__(
        self,
        unified_agent: UnifiedAgent,
        tool_registry: ToolRegistry,
        config: Optional[MCPGatewayConfig] = None
    ):
        self.unified_agent = unified_agent
        self.tool_registry = tool_registry
        self.config = config or MCPGatewayConfig()
        
        # Connection management
        self._connections: Dict[str, WebSocket] = {}
        self._connection_metadata: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        
        # Rate limiting (simple in-memory, use Redis for production)
        self._rate_limits: Dict[str, List[float]] = {}
    
    async def handle_websocket(self, websocket: WebSocket, user_id: UUID, account_id: UUID):
        """
        Handle WebSocket connection for MCP protocol
        
        Args:
            websocket: WebSocket connection
            user_id: Authenticated user ID
            account_id: Account ID
        """
        await websocket.accept()
        connection_id = f"{user_id}_{account_id}"
        
        async with self._lock:
            self._connections[connection_id] = websocket
            self._connection_metadata[connection_id] = {
                "user_id": str(user_id),
                "account_id": str(account_id),
                "connected_at": asyncio.get_event_loop().time(),
                "request_count": 0
            }
        
        logger.info(
            f"MCP Gateway: WebSocket connected",
            extra={
                "connection_id": connection_id,
                "user_id": str(user_id),
                "total_connections": len(self._connections)
            }
        )
        
        try:
            while True:
                # Receive MCP request
                data = await websocket.receive_text()
                
                # Parse MCP message
                try:
                    message = json.loads(data)
                    request = self._parse_mcp_request(message, user_id, account_id)
                except Exception as e:
                    await self._send_error(
                        websocket,
                        request_id=message.get("id", "unknown"),
                        error_code=-32600,  # Invalid Request
                        error_message=f"Failed to parse request: {e}"
                    )
                    continue
                
                # Rate limit check
                if not await self._check_rate_limit(connection_id):
                    await self._send_error(
                        websocket,
                        request_id=request.request_id,
                        error_code=-32000,  # Server error - Rate limit exceeded
                        error_message="Rate limit exceeded"
                    )
                    continue
                
                # Process request
                await self._process_mcp_request(websocket, request)
                
        except WebSocketDisconnect:
            logger.info(f"MCP Gateway: WebSocket disconnected", extra={"connection_id": connection_id})
        except Exception as e:
            logger.error(f"MCP Gateway: Error handling WebSocket", exc_info=True, extra={"connection_id": connection_id})
        finally:
            async with self._lock:
                self._connections.pop(connection_id, None)
                self._connection_metadata.pop(connection_id, None)
    
    async def handle_http_stream(
        self,
        request_data: Dict[str, Any],
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> StreamingResponse:
        """
        Handle HTTP streaming request (SSE) for MCP protocol
        
        Args:
            request_data: Request payload
            user_id: Authenticated user ID
            account_id: Account ID
            workspace_id: Optional workspace ID
            
        Returns:
            StreamingResponse with SSE format
        """
        # Parse MCP request
        request = self._parse_mcp_request(
            {
                "method": request_data.get("method", "sampling/complete"),
                "params": request_data.get("params", {}),
                "id": request_data.get("request_id", "http_req")
            },
            user_id,
            account_id,
            workspace_id
        )
        
        async def generate_stream() -> AsyncGenerator[str, None]:
            """Generate SSE stream"""
            try:
                async for event in self._process_mcp_request_stream(request):
                    yield f"data: {json.dumps(event)}\n\n"
                
                yield "data: [DONE]\n\n"
            except Exception as e:
                error_event = {
                    "type": "error",
                    "request_id": request.request_id,
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": str(e)
                    }
                }
                yield f"data: {json.dumps(error_event)}\n\n"
        
        return StreamingResponse(
            generate_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"  # Disable nginx buffering
            }
        )
    
    async def handle_http_json(
        self,
        request_data: Dict[str, Any],
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Handle HTTP JSON request (non-streaming) for MCP protocol
        
        Args:
            request_data: Request payload
            user_id: Authenticated user ID
            account_id: Account ID
            workspace_id: Optional workspace ID
            
        Returns:
            JSON response
        """
        # Parse MCP request
        request = self._parse_mcp_request(
            {
                "method": request_data.get("method", "sampling/complete"),
                "params": request_data.get("params", {}),
                "id": request_data.get("request_id", "http_req")
            },
            user_id,
            account_id,
            workspace_id
        )
        
        # Process request (non-streaming)
        response = await self._process_mcp_request_sync(request)
        
        return {
            "request_id": response.request_id,
            "success": response.success,
            "result": response.result,
            "error": response.error
        }
    
    def _parse_mcp_request(
        self,
        message: Dict[str, Any],
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> MCPRequest:
        """Parse MCP protocol message into MCPRequest"""
        return MCPRequest(
            method=message.get("method", "sampling/complete"),
            params=message.get("params", {}),
            request_id=message.get("id", "unknown"),
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
    
    async def _process_mcp_request(self, websocket: WebSocket, request: MCPRequest):
        """Process MCP request and send response via WebSocket"""
        try:
            if request.method == "initialize":
                result = await self._handle_initialize(request)
            elif request.method == "tools/list":
                result = await self._handle_tools_list(request)
            elif request.method == "tools/call":
                result = await self._handle_tools_call(request)
            elif request.method == "resources/list":
                result = await self._handle_resources_list(request)
            elif request.method == "resources/read":
                result = await self._handle_resources_read(request)
            elif request.method == "sampling/complete":
                result = await self._handle_sampling_complete(request, websocket)
            else:
                await self._send_error(
                    websocket,
                    request_id=request.request_id,
                    error_code=-32601,
                    error_message=f"Method not found: {request.method}"
                )
                return
            
            # Send response
            response = {
                "jsonrpc": "2.0",
                "id": request.request_id,
                "result": result
            }
            await websocket.send_text(json.dumps(response))
            
        except Exception as e:
            logger.error(f"MCP Gateway: Error processing request", exc_info=True)
            await self._send_error(
                websocket,
                request_id=request.request_id,
                error_code=-32603,  # Internal error
                error_message=str(e)
            )
    
    async def _process_mcp_request_stream(
        self,
        request: MCPRequest
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Process MCP request and yield streaming events"""
        try:
            if request.method == "sampling/complete":
                async for event in self._handle_sampling_complete_stream(request):
                    yield event
            else:
                # For non-streaming methods, execute sync and yield once
                if request.method == "tools/list":
                    result = await self._handle_tools_list(request)
                elif request.method == "tools/call":
                    result = await self._handle_tools_call(request)
                elif request.method == "resources/list":
                    result = await self._handle_resources_list(request)
                else:
                    yield {
                        "type": "error",
                        "request_id": request.request_id,
                        "error": {
                            "code": "METHOD_NOT_FOUND",
                            "message": f"Unknown method: {request.method}"
                        }
                    }
                    return
                
                yield {
                    "type": "result",
                    "request_id": request.request_id,
                    "result": result
                }
                
        except Exception as e:
            logger.error(f"MCP Gateway: Error processing stream request", exc_info=True)
            yield {
                "type": "error",
                "request_id": request.request_id,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": str(e)
                }
            }
    
    async def _process_mcp_request_sync(self, request: MCPRequest) -> MCPResponse:
        """Process MCP request synchronously (non-streaming)"""
        try:
            if request.method == "tools/list":
                result = await self._handle_tools_list(request)
            elif request.method == "tools/call":
                result = await self._handle_tools_call(request)
            elif request.method == "resources/list":
                result = await self._handle_resources_list(request)
            elif request.method == "sampling/complete":
                # For sync, collect all stream events
                result = None
                async for event in self._handle_sampling_complete_stream(request):
                    if event.get("type") == "result":
                        result = event.get("result")
                if result is None:
                    raise ValueError("No result from sampling/complete")
            else:
                return MCPResponse(
                    request_id=request.request_id,
                    success=False,
                    error={
                        "code": "METHOD_NOT_FOUND",
                        "message": f"Unknown method: {request.method}"
                    }
                )
            
            return MCPResponse(
                request_id=request.request_id,
                success=True,
                result=result
            )
            
        except Exception as e:
            logger.error(f"MCP Gateway: Error processing sync request", exc_info=True)
            return MCPResponse(
                request_id=request.request_id,
                success=False,
                error={
                    "code": "INTERNAL_ERROR",
                    "message": str(e)
                }
            )
    
    # ------------------------- MCP Protocol Handlers -------------------------

    async def _handle_initialize(self, request: MCPRequest) -> Dict[str, Any]:
        """Handle MCP initialize request"""
        # Return server capabilities
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {
                    "listChanged": False
                },
                "resources": {
                    "subscribe": False,
                    "listChanged": False
                },
                "prompts": {
                    "listChanged": False
                },
                "logging": {}
            },
            "serverInfo": {
                "name": "synteraiq-mcp-gateway",
                "version": "1.0.0"
            }
        }

    async def _handle_tools_list(self, request: MCPRequest) -> Dict[str, Any]:
        """Handle MCP tools/list request"""
        # Get all tools from registry (returns List[Dict[str, Any]])
        tools = self.tool_registry.available_tools()

        # Convert to MCP format
        mcp_tools = []
        for tool in tools:
            mcp_tools.append({
                "name": tool.get("name", ""),
                "description": tool.get("description", ""),
                "inputSchema": tool.get("input_schema", {
                    "type": "object",
                    "properties": {}
                })
            })

        return {"tools": mcp_tools}
    
    async def _handle_tools_call(
        self,
        request: MCPRequest
    ) -> Dict[str, Any]:
        """Handle MCP tools/call request"""
        tool_name = request.params.get("name")
        arguments = request.params.get("arguments", {})
        
        if not tool_name:
            raise ValueError("Tool name required")
        
        # Build tool context
        from ai_platform.agents.tools.base import ToolContext
        context = self.tool_registry.build_tool_context(
            user_id=request.user_id,
            account_id=request.account_id,
            workspace_id=request.workspace_id,
            playbook_id=None,
            locale=request.params.get("locale"),
            request_id=request.request_id,
            row_context=request.params.get("row_context")
        )
        
        # Execute tool
        result = await self.tool_registry.execute(tool_name, arguments, context)
        
        # Format as MCP response
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(result) if not isinstance(result, str) else result
                }
            ]
        }
    
    async def _handle_resources_list(self, request: MCPRequest) -> Dict[str, Any]:
        """Handle MCP resources/list request"""
        # Get available resources (documents, context, etc.)
        # This would integrate with your context manager
        resources = [
            {
                "uri": f"capex://proposals",
                "name": "CapEx Proposals",
                "description": "All CapEx proposals in workspace",
                "mimeType": "application/json"
            },
            {
                "uri": f"capex://budgets",
                "name": "Budget Data",
                "description": "Budget information",
                "mimeType": "application/json"
            }
        ]
        
        return {"resources": resources}

    async def _handle_resources_read(self, request: MCPRequest) -> Dict[str, Any]:
        """Handle MCP resources/read request"""
        uri = request.params.get("uri")

        if not uri:
            raise ValueError("Resource URI required")

        # Parse URI and fetch resource content
        # This is a placeholder - implement based on your resource types
        content = f"Resource content for: {uri}"

        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "text/plain",
                    "text": content
                }
            ]
        }

    async def _handle_sampling_complete(
        self,
        request: MCPRequest,
        websocket: WebSocket
    ) -> Dict[str, Any]:
        """Handle MCP sampling/complete request (WebSocket streaming)"""
        messages = request.params.get("messages", [])
        
        # Convert MCP messages to agent format
        user_message = None
        for msg in messages:
            if msg.get("role") == "user":
                user_message = msg.get("content", [{}])[0].get("text", "")
                break
        
        if not user_message:
            raise ValueError("User message required")
        
        # Route through Unified Agent
        result = await self.unified_agent.handle(
            message=user_message,
            user_id=request.user_id,
            account_id=request.account_id,
            workspace_id=request.workspace_id,
            locale=request.params.get("locale"),
            request_id=request.request_id,
            row_context=request.params.get("row_context")
        )
        
        # Format response
        if result and result.message:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": result.message
                    }
                ],
                "stopReason": "end_turn",
                "usage": request.params.get("usage", {})
            }
        
        return {
            "content": [{"type": "text", "text": "No response"}],
            "stopReason": "end_turn"
        }
    
    async def _handle_sampling_complete_stream(
        self,
        request: MCPRequest
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Handle MCP sampling/complete request (streaming)"""
        messages = request.params.get("messages", [])
        
        # Convert MCP messages to agent format
        user_message = None
        for msg in messages:
            if msg.get("role") == "user":
                user_message = msg.get("content", [{}])[0].get("text", "")
                break
        
        if not user_message:
            yield {
                "type": "error",
                "request_id": request.request_id,
                "error": {"code": "INVALID_REQUEST", "message": "User message required"}
            }
            return
        
        # Send context event
        yield {
            "type": "context",
            "request_id": request.request_id,
            "data": {
                "sources": [],
                "tools_available": len(self.tool_registry.available_tools())
            }
        }
        
        # Route through Unified Agent (streaming would require agent changes)
        result = await self.unified_agent.handle(
            message=user_message,
            user_id=request.user_id,
            account_id=request.account_id,
            workspace_id=request.workspace_id,
            locale=request.params.get("locale"),
            request_id=request.request_id,
            row_context=request.params.get("row_context")
        )
        
        # Stream response tokens (simplified - would need actual streaming from agent)
        if result and result.message:
            # Split message into chunks for streaming simulation
            words = result.message.split()
            for i, word in enumerate(words):
                yield {
                    "type": "token",
                    "request_id": request.request_id,
                    "content": word + (" " if i < len(words) - 1 else "")
                }
        
        # Final result
        yield {
            "type": "result",
            "request_id": request.request_id,
            "result": {
                "content": [{"type": "text", "text": result.message if result else ""}],
                "stopReason": "end_turn"
            }
        }
    
    # ------------------------- Helper Methods -------------------------
    
    async def _check_rate_limit(self, connection_id: str) -> bool:
        """Check if request is within rate limit"""
        now = asyncio.get_event_loop().time()
        
        # Get recent requests
        if connection_id not in self._rate_limits:
            self._rate_limits[connection_id] = []
        
        requests = self._rate_limits[connection_id]
        
        # Remove requests older than 1 minute
        requests[:] = [req_time for req_time in requests if now - req_time < 60]
        
        # Check limit
        if len(requests) >= self.config.rate_limit_per_user:
            return False
        
        # Add current request
        requests.append(now)
        return True
    
    async def _send_error(
        self,
        websocket: WebSocket,
        request_id: str,
        error_code: int,
        error_message: str
    ):
        """Send error response via WebSocket"""
        response = {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": error_code,
                "message": error_message
            }
        }
        await websocket.send_text(json.dumps(response))

