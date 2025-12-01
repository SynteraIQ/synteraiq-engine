"""
SynteraIQ MCP Server scaffold.

Exposes:
  - list_tools: enumerate available tools with schemas
  - describe_tool: return metadata for a tool
  - execute_tool: run a tool with tenancy-aware context
  - health: basic liveness check

Integrates with the existing ToolRegistry for business tools.
Retrieval/tool wiring can be added via adapters that implement BaseTool.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from uuid import UUID

from ai_platform.agents.tools.registry import ToolRegistry
from ai_platform.agents.tools.base import BaseTool, ToolContext, ToolInput

logger = logging.getLogger(__name__)


@dataclass
class MCPToolDescriptor:
    name: str
    description: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    required_permissions: List[str]


class MCPTenantContext:
    """Simple holder for tenancy/auth context passed in from caller."""

    def __init__(
        self,
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        locale: Optional[str] = None,
        request_id: Optional[str] = None,
        row_context: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.user_id = user_id
        self.account_id = account_id
        self.workspace_id = workspace_id
        self.playbook_id = playbook_id
        self.locale = locale
        self.request_id = request_id
        self.row_context = row_context


class MCPToolAdapter:
    """Adapter that wraps a BaseTool for MCP exposure."""

    def __init__(self, tool: BaseTool):
        self.tool = tool

    def describe(self) -> MCPToolDescriptor:
        # Derive JSON schema from Pydantic model if available
        input_schema = {}
        output_schema = {}
        if hasattr(self.tool, "input_model"):
            try:
                input_schema = self.tool.input_model.model_json_schema()
            except Exception:
                input_schema = {}
        if hasattr(self.tool, "output_model"):
            try:
                output_schema = self.tool.output_model.model_json_schema()
            except Exception:
                output_schema = {}

        return MCPToolDescriptor(
            name=self.tool.name,
            description=self.tool.description,
            input_schema=input_schema,
            output_schema=output_schema,
            required_permissions=list(self.tool.required_permissions or []),
        )

    async def execute(self, payload: Dict[str, Any], context: ToolContext) -> Dict[str, Any]:
        # Validate payload via Pydantic if available
        parsed_payload: ToolInput | Dict[str, Any]
        if hasattr(self.tool, "input_model"):
            parsed_payload = self.tool.input_model(**payload)
        else:
            parsed_payload = payload
        result = await self.tool.run(parsed_payload, context)
        # Serialize output
        if hasattr(result, "model_dump"):
            return result.model_dump()
        if hasattr(result, "__dict__"):
            return result.__dict__
        return result  # type: ignore[return-value]


class MCPToolRegistry:
    """Lightweight wrapper exposing ToolRegistry tools (and optional extras) to MCP."""

    def __init__(
        self,
        tool_registry: ToolRegistry,
        allowed_tools: Optional[List[str]] = None,
        extra_tools: Optional[Dict[str, BaseTool]] = None,
    ):
        self._registry = tool_registry
        self._allowed = set(allowed_tools) if allowed_tools else None
        self._extra = extra_tools or {}

    def _is_allowed(self, name: str) -> bool:
        return not self._allowed or name in self._allowed

    def _get_tool(self, name: str) -> BaseTool:
        if not self._is_allowed(name):
            raise PermissionError(f"Tool '{name}' is not exposed via MCP")
        if name in self._extra:
            return self._extra[name]
        tool = self._registry.get(name)
        if tool is None:
            raise KeyError(f"Tool '{name}' not found")
        return tool

    def list_tools(self) -> List[MCPToolDescriptor]:
        tools: List[MCPToolDescriptor] = []
        # Registry tools
        for descriptor in self._registry.list_all():
            if not self._is_allowed(descriptor.name):
                continue
            adapter = MCPToolAdapter(descriptor.instance)
            tools.append(adapter.describe())
        # Extra tools
        for name, tool in self._extra.items():
            if not self._is_allowed(name):
                continue
            tools.append(MCPToolAdapter(tool).describe())
        return tools

    def describe_tool(self, name: str) -> MCPToolDescriptor:
        tool = self._get_tool(name)
        return MCPToolAdapter(tool).describe()

    async def execute_tool(self, name: str, payload: Dict[str, Any], tenant: MCPTenantContext) -> Dict[str, Any]:
        tool = self._get_tool(name)
        context = ToolContext(
            user_id=tenant.user_id,
            account_id=tenant.account_id,
            workspace_id=tenant.workspace_id,
            playbook_id=tenant.playbook_id,
            request_id=tenant.request_id,
            locale=tenant.locale,
            row_context=tenant.row_context,
        )
        adapter = MCPToolAdapter(tool)
        return await adapter.execute(payload, context)


class MCPServer:
    """
    Minimal MCP server interface.

    Note: This is a protocol-level scaffold. Transport (HTTP/websocket) should
    be provided by the caller (e.g., FastAPI, aiohttp).
    """

    def __init__(
        self,
        tool_registry: ToolRegistry,
        allowed_tools: Optional[List[str]] = None,
        extra_tools: Optional[Dict[str, BaseTool]] = None,
    ):
        self.tools = MCPToolRegistry(tool_registry, allowed_tools, extra_tools)

    async def handle_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch MCP-style request (very thin example)."""
        try:
            action = request.get("action")
            if action == "list_tools":
                data = [desc.__dict__ for desc in self.tools.list_tools()]
                return {"ok": True, "data": data}

            if action == "describe_tool":
                name = request["name"]
                desc = self.tools.describe_tool(name)
                return {"ok": True, "data": desc.__dict__}

            if action == "execute_tool":
                name = request["name"]
                payload = request.get("payload", {})
                tenant_raw = request.get("tenant", {})
                tenant = MCPTenantContext(
                    user_id=UUID(tenant_raw["user_id"]),
                    account_id=UUID(tenant_raw["account_id"]),
                    workspace_id=UUID(tenant_raw["workspace_id"]) if tenant_raw.get("workspace_id") else None,
                    playbook_id=UUID(tenant_raw["playbook_id"]) if tenant_raw.get("playbook_id") else None,
                    locale=tenant_raw.get("locale"),
                    request_id=tenant_raw.get("request_id"),
                    row_context=tenant_raw.get("row_context"),
                )
                result = await self.tools.execute_tool(name, payload, tenant)
                return {"ok": True, "data": result}

            if action == "health":
                return {"ok": True, "data": {"status": "healthy"}}

            return {"ok": False, "error": f"Unknown action '{action}'"}
        except Exception as exc:
            logger.error("MCP request failed: %s", exc, exc_info=True)
            return {"ok": False, "error": str(exc)}


# Simple runner for debugging (JSON lines over stdin/stdout)
async def _main_loop(server: MCPServer):
    loop = asyncio.get_event_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await loop.connect_read_pipe(lambda: protocol, getattr(asyncio, "streams", None) and asyncio.sys.stdin or None)
    while True:
        line = await loop.run_in_executor(None, input)
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            print(json.dumps({"ok": False, "error": "Invalid JSON"}))
            continue
        resp = await server.handle_request(req)
        print(json.dumps(resp))


if __name__ == "__main__":
    # Placeholder: wire a real SQLAlchemy session and ToolRegistry in production
    raise SystemExit("MCPServer runner is not configured; integrate with your transport instead.")
