"""
IBM MCP Context Forge Adapter

Integrates SynteraIQ AI Platform with IBM MCP Context Forge Gateway.
This adapter:
- Registers SynteraIQ REST API endpoints as MCP tools in Context Forge
- Provides a client to communicate with Context Forge
- Manages tool registration and updates
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx

from ai_platform.agents.tools.registry import ToolRegistry, ToolDescriptor

logger = logging.getLogger(__name__)


class ContextForgeAdapter:
    """
    Adapter for IBM MCP Context Forge Gateway
    
    This adapter:
    - Registers SynteraIQ tools as MCP tools in Context Forge
    - Manages virtual server registration
    - Provides methods to interact with Context Forge
    """
    
    def __init__(
        self,
        context_forge_url: str,
        admin_api_key: Optional[str] = None,
        basic_auth_password: Optional[str] = None,
        timeout: int = 30
    ):
        """
        Initialize Context Forge adapter
        
        Args:
            context_forge_url: Base URL of Context Forge Gateway (e.g., http://localhost:4444)
            admin_api_key: Optional API key for admin API authentication
            basic_auth_password: Optional password for basic auth
            timeout: Request timeout in seconds
        """
        self.context_forge_url = context_forge_url.rstrip('/')
        self.admin_api_key = admin_api_key
        self.basic_auth_password = basic_auth_password
        self.timeout = timeout
        
        # Build auth headers
        self.auth_headers = {}
        if admin_api_key:
            self.auth_headers["X-API-Key"] = admin_api_key
        elif basic_auth_password:
            # Basic auth will be handled by httpx.BasicAuth
            self._basic_auth = httpx.BasicAuth("admin", basic_auth_password)
        else:
            self._basic_auth = None
        
        self.client = httpx.AsyncClient(
            base_url=self.context_forge_url,
            timeout=self.timeout,
            headers=self.auth_headers
        )
    
    async def register_virtual_server(
        self,
        server_name: str,
        base_url: str,
        description: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Register a virtual MCP server in Context Forge
        
        This registers our SynteraIQ API as a virtual server that Context Forge
        can expose as MCP tools.
        
        Args:
            server_name: Name of the virtual server (e.g., "synteraiq")
            base_url: Base URL of our API (e.g., http://localhost:8000)
            description: Optional description
            
        Returns:
            Registration response
        """
        payload = {
            "name": server_name,
            "baseUrl": base_url,
            "description": description or f"SynteraIQ {server_name} server",
            "type": "virtual"
        }
        
        try:
            auth = self._basic_auth if self._basic_auth else None
            response = await self.client.post(
                "/api/admin/virtual-servers",
                json=payload,
                auth=auth
            )
            response.raise_for_status()
            
            logger.info(
                f"Registered virtual server: {server_name}",
                extra={"server_name": server_name, "base_url": base_url}
            )
            
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Failed to register virtual server: {e}", exc_info=True)
            raise
    
    async def register_rest_tool(
        self,
        tool_name: str,
        endpoint: str,
        method: str = "POST",
        description: Optional[str] = None,
        input_schema: Optional[Dict[str, Any]] = None,
        server_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Register a REST API endpoint as an MCP tool in Context Forge
        
        Args:
            tool_name: Name of the tool (e.g., "create_proposal")
            endpoint: REST endpoint path (e.g., "/api/v1/proposals")
            method: HTTP method (GET, POST, PUT, DELETE)
            description: Tool description
            input_schema: JSON schema for tool inputs
            server_name: Name of the virtual server (optional)
            
        Returns:
            Registration response
        """
        payload = {
            "name": tool_name,
            "endpoint": endpoint,
            "method": method,
            "description": description or f"SynteraIQ {tool_name} tool",
            "inputSchema": input_schema or {
                "type": "object",
                "properties": {}
            }
        }
        
        if server_name:
            payload["server"] = server_name
        
        try:
            auth = self._basic_auth if self._basic_auth else None
            response = await self.client.post(
                "/api/admin/tools",
                json=payload,
                auth=auth
            )
            response.raise_for_status()
            
            logger.info(
                f"Registered REST tool: {tool_name}",
                extra={"tool_name": tool_name, "endpoint": endpoint}
            )
            
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Failed to register REST tool: {e}", exc_info=True)
            raise
    
    async def register_synteraiq_tools(
        self,
        tool_registry: ToolRegistry,
        api_base_url: str,
        server_name: str = "synteraiq"
    ) -> List[Dict[str, Any]]:
        """
        Register all SynterAIQ tools from ToolRegistry as MCP tools
        
        This converts all tools in the registry to REST endpoints that
        Context Forge can expose as MCP tools.
        
        Args:
            tool_registry: ToolRegistry instance
            api_base_url: Base URL of our API (e.g., http://localhost:8000)
            server_name: Name of the virtual server
            
        Returns:
            List of registered tool responses
        """
        # First, register the virtual server
        await self.register_virtual_server(
            server_name=server_name,
            base_url=api_base_url,
            description="SynteraIQ AI Platform MCP Server"
        )
        
        # Get all tools from registry
        tools = tool_registry.list_tools()
        registered = []
        
        for tool_descriptor in tools:
            try:
                # Convert tool to REST endpoint registration
                tool_name = tool_descriptor.name
                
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
                
                # Register as REST tool
                # Note: This assumes we have a REST endpoint wrapper for tools
                # You'll need to create REST endpoints that wrap tool execution
                result = await self.register_rest_tool(
                    tool_name=tool_name,
                    endpoint=f"/api/v1/mcp/tools/{tool_name}/execute",
                    method="POST",
                    description=tool_descriptor.description,
                    input_schema=input_schema,
                    server_name=server_name
                )
                
                registered.append(result)
                
            except Exception as e:
                logger.warning(
                    f"Failed to register tool {tool_descriptor.name}: {e}",
                    exc_info=True
                )
        
        logger.info(
            f"Registered {len(registered)}/{len(tools)} tools with Context Forge",
            extra={"registered_count": len(registered), "total_tools": len(tools)}
        )
        
        return registered
    
    async def list_tools(self, server_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """List all tools registered in Context Forge"""
        try:
            params = {}
            if server_name:
                params["server"] = server_name
            
            auth = self._basic_auth if self._basic_auth else None
            response = await self.client.get(
                "/api/admin/tools",
                params=params,
                auth=auth
            )
            response.raise_for_status()
            
            return response.json().get("tools", [])
        except httpx.HTTPError as e:
            logger.error(f"Failed to list tools: {e}", exc_info=True)
            raise
    
    async def get_mcp_endpoint(self) -> str:
        """
        Get the MCP endpoint URL for clients to connect to
        
        Returns:
            MCP endpoint URL (e.g., http://localhost:4444/mcp)
        """
        return f"{self.context_forge_url}/mcp"
    
    async def health_check(self) -> bool:
        """Check if Context Forge Gateway is healthy"""
        try:
            response = await self.client.get("/health")
            return response.status_code == 200
        except Exception:
            return False
    
    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()


class ContextForgeClient:
    """
    Client for communicating with MCP Context Forge Gateway
    
    This client allows making MCP protocol requests through Context Forge
    """
    
    def __init__(
        self,
        context_forge_url: str,
        timeout: int = 30
    ):
        """
        Initialize Context Forge client
        
        Args:
            context_forge_url: Base URL of Context Forge Gateway
            timeout: Request timeout in seconds
        """
        self.context_forge_url = context_forge_url.rstrip('/')
        self.timeout = timeout
        self.client = httpx.AsyncClient(
            base_url=self.context_forge_url,
            timeout=self.timeout
        )
    
    async def call_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        server_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Call an MCP tool through Context Forge
        
        Args:
            tool_name: Name of the tool to call
            arguments: Tool arguments
            server_name: Optional server name to route to
            
        Returns:
            Tool execution result
        """
        payload = {
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            },
            "jsonrpc": "2.0",
            "id": "req-1"
        }
        
        if server_name:
            payload["params"]["server"] = server_name
        
        try:
            response = await self.client.post(
                "/mcp",
                json=payload
            )
            response.raise_for_status()
            
            result = response.json()
            if "error" in result:
                raise ValueError(f"Tool call error: {result['error']}")
            
            return result.get("result", {})
        except httpx.HTTPError as e:
            logger.error(f"Failed to call tool {tool_name}: {e}", exc_info=True)
            raise
    
    async def list_tools(self) -> List[Dict[str, Any]]:
        """List all available MCP tools"""
        payload = {
            "method": "tools/list",
            "params": {},
            "jsonrpc": "2.0",
            "id": "req-1"
        }
        
        try:
            response = await self.client.post("/mcp", json=payload)
            response.raise_for_status()
            
            result = response.json()
            if "error" in result:
                raise ValueError(f"List tools error: {result['error']}")
            
            return result.get("result", {}).get("tools", [])
        except httpx.HTTPError as e:
            logger.error(f"Failed to list tools: {e}", exc_info=True)
            raise
    
    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()

