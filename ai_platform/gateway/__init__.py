"""
MCP Gateway Layer

Model Context Protocol (MCP) gateway for exposing SynteraIQ tools to AI clients.

Components:
- MCPGateway: Core protocol implementation (JSON-RPC 2.0, WebSocket, HTTP, SSE)
- Router: FastAPI endpoints for MCP protocol
- Context Forge: Optional IBM Context Forge integration

See README.md for usage and configuration.
"""

# MCP Gateway
from .mcp_gateway import MCPGateway, MCPGatewayConfig, MCPRequest, MCPResponse
from .router import router as mcp_router, setup_mcp_gateway

# IBM MCP Context Forge integration (optional)
from .context_forge_adapter import ContextForgeAdapter, ContextForgeClient
from .context_forge_integration import router as context_forge_router, setup_context_forge_integration

__all__ = [
    # MCP Gateway
    "MCPGateway",
    "MCPGatewayConfig",
    "MCPRequest",
    "MCPResponse",
    "mcp_router",
    "setup_mcp_gateway",
    # Context Forge (optional)
    "ContextForgeAdapter",
    "ContextForgeClient",
    "context_forge_router",
    "setup_context_forge_integration",
]

