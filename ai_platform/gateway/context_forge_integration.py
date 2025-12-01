"""
IBM MCP Context Forge Integration

Complete integration of SynteraIQ with IBM MCP Context Forge Gateway.
This module provides:
- FastAPI endpoints that wrap tool execution for Context Forge
- Tool registration service
- Configuration management
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from uuid import UUID
import sys
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ai_platform.agents.tools.registry import ToolRegistry
from ai_platform.agents.tools.base import ToolContext
from ai_platform.gateway.context_forge_adapter import ContextForgeAdapter, ContextForgeClient

# Import authentication dependencies
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from api_gateway.dependencies.auth import CurrentUser, get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/mcp", tags=["mcp-context-forge"])


# Request/Response Models
class ToolExecuteRequest(BaseModel):
    """Request model for tool execution"""
    arguments: Dict[str, Any]
    user_id: Optional[str] = None
    account_id: Optional[str] = None
    workspace_id: Optional[str] = None
    locale: Optional[str] = None
    row_context: Optional[Dict[str, Any]] = None


class ToolExecuteResponse(BaseModel):
    """Response model for tool execution"""
    success: bool
    result: Any = None
    error: Optional[str] = None


# Global adapter instance (set during app startup)
_adapter_instance: Optional[ContextForgeAdapter] = None
_tool_registry_instance: Optional[ToolRegistry] = None


def setup_context_forge_integration(
    adapter: ContextForgeAdapter,
    tool_registry: ToolRegistry
):
    """
    Setup Context Forge integration.
    
    Call this during FastAPI app startup.
    
    Args:
        adapter: ContextForgeAdapter instance
        tool_registry: ToolRegistry instance
    """
    global _adapter_instance, _tool_registry_instance
    _adapter_instance = adapter
    _tool_registry_instance = tool_registry


async def get_adapter(request: Request) -> ContextForgeAdapter:
    """Get adapter instance from app state"""
    adapter = getattr(request.app.state, 'context_forge_adapter', None)
    if adapter is None:
        raise HTTPException(
            status_code=500,
            detail="Context Forge adapter not initialized"
        )
    return adapter


async def get_tool_registry(request: Request) -> ToolRegistry:
    """Get tool registry instance from app state"""
    tool_registry = getattr(request.app.state, 'tool_registry', None)
    if tool_registry is None:
        raise HTTPException(
            status_code=500,
            detail="Tool registry not initialized"
        )
    return tool_registry


@router.post("/tools/{tool_name}/execute")
async def execute_tool(
    tool_name: str,
    tool_request: ToolExecuteRequest,
    current_user: CurrentUser = Depends(get_current_user),
    tool_registry: ToolRegistry = Depends(get_tool_registry),
) -> ToolExecuteResponse:
    """
    Execute a tool (endpoint for Context Forge to call)

    This endpoint wraps tool execution so Context Forge can call it
    as a REST endpoint and expose it as an MCP tool.

    Requires authentication via Bearer token in Authorization header.

    Args:
        tool_name: Name of the tool to execute
        tool_request: Tool execution request
        current_user: Authenticated user from JWT token
        tool_registry: Tool registry instance

    Returns:
        Tool execution result
    """
    # Use user_id from request if provided (for delegation), otherwise from auth
    final_user_id = UUID(tool_request.user_id) if tool_request.user_id else current_user.id
    final_account_id = UUID(tool_request.account_id) if tool_request.account_id else current_user.account_id
    final_workspace_id = UUID(tool_request.workspace_id) if tool_request.workspace_id else current_user.workspace_id

    try:
        # Build tool context
        context = tool_registry.build_tool_context(
            user_id=final_user_id,
            account_id=final_account_id,
            workspace_id=final_workspace_id,
            playbook_id=None,
            locale=tool_request.locale or current_user.locale,
            request_id=None,
            row_context=tool_request.row_context
        )

        # Execute tool
        result = await tool_registry.execute(
            tool_name=tool_name,
            payload=tool_request.arguments,
            context=context
        )

        return ToolExecuteResponse(
            success=True,
            result=result
        )

    except Exception as e:
        logger.error(f"Tool execution failed: {e}", exc_info=True)
        return ToolExecuteResponse(
            success=False,
            error=str(e)
        )


@router.get("/tools")
async def list_tools(
    server_name: Optional[str] = None,
    tool_registry: ToolRegistry = Depends(get_tool_registry),
) -> Dict[str, Any]:
    """
    List all tools (for Context Forge registration)

    Returns list of all available tools with their schemas.
    Public endpoint - no authentication required for tool discovery.
    """
    tools = tool_registry.list_tools()

    tool_list = []
    for tool_descriptor in tools:
        # Get tool schema if available
        input_schema = {
            "type": "object",
            "properties": {}
        }

        if hasattr(tool_descriptor.instance, "get_schema"):
            try:
                tool_schema = tool_descriptor.instance.get_schema()
                input_schema = tool_schema if tool_schema else input_schema
            except Exception:
                pass

        tool_list.append({
            "name": tool_descriptor.name,
            "description": tool_descriptor.description,
            "inputSchema": input_schema
        })

    return {
        "tools": tool_list,
        "server": server_name or "synteraiq"
    }


@router.post("/register")
async def register_tools_with_context_forge(
    context_forge_url: str,
    api_base_url: str,
    server_name: str = "synteraiq",
    admin_api_key: Optional[str] = None,
    basic_auth_password: Optional[str] = None
) -> Dict[str, Any]:
    """
    Register all SynterAIQ tools with Context Forge Gateway
    
    This endpoint triggers tool registration with Context Forge.
    In production, this should be called during app startup.
    
    Args:
        context_forge_url: URL of Context Forge Gateway
        api_base_url: Base URL of this API
        server_name: Name for the virtual server
        admin_api_key: Optional admin API key
        basic_auth_password: Optional basic auth password
        
    Returns:
        Registration result
    """
    tool_registry = await get_tool_registry()
    
    # Create adapter
    adapter = ContextForgeAdapter(
        context_forge_url=context_forge_url,
        admin_api_key=admin_api_key,
        basic_auth_password=basic_auth_password
    )
    
    try:
        # Register all tools
        registered = await adapter.register_synteraiq_tools(
            tool_registry=tool_registry,
            api_base_url=api_base_url,
            server_name=server_name
        )
        
        return {
            "success": True,
            "registered_count": len(registered),
            "tools": registered
        }
    except Exception as e:
        logger.error(f"Failed to register tools: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }
    finally:
        await adapter.close()


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "mcp-context-forge-integration"
    }

