"""MCP server setup with generic and dynamic per-assistant tools."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from mcp.server import Server
from mcp.server.fastapi import sse_endpoint

from ai_platform.tools.mcp_gateway.assistant_service import (
    IntegrationConfig,
    assistant_to_config,
    call_assistant,
    load_assistant,
    list_active_assistants,
)
from ai_platform.tools.mcp_gateway.playbook_loader import load_playbook_integrations, validate_integrations
from ai_platform.tools.mcp_gateway.native_tool_adapter import NativeToolAdapter
from ai_platform.tools.mcp_gateway.models import SessionLocal, Assistant
from ai_platform.tools.mcp_gateway.config import get_settings

logger = logging.getLogger(__name__)

server = Server("synteraiq_mcp_gateway")
settings = get_settings()
ALLOWED_TOOLS = (
    set(t.strip() for t in settings.allowed_tools.split(",")) if settings.allowed_tools else None
)
_native_adapter = NativeToolAdapter()
_registered_tools: set[str] = set()


class InvokeAssistantArgs(BaseModel):
    tenant_id: str = Field(..., description="Tenant identifier")
    assistant_slug: str = Field(..., description="Assistant slug")
    conversation_id: Optional[str] = Field(None, description="Conversation id (optional)")
    message: str = Field(..., description="User message")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Optional metadata payload")


def _invoke_assistant_logic(args: InvokeAssistantArgs, session: Session) -> Dict[str, Any]:
    # Try playbook integrations first (tenant-aware), then fall back to assistants table.
    for integ in load_playbook_integrations(session):
        if integ.type != "assistant":
            continue
        if integ.slug != args.assistant_slug:
            continue
        if integ.tenant_id and integ.tenant_id != args.tenant_id:
            continue
        result = call_assistant(
            integ,
            tenant_id=args.tenant_id,
            assistant_slug=args.assistant_slug,
            message=args.message,
            conversation_id=args.conversation_id,
            metadata=args.metadata,
        )
        if "error" in result:
            return {"type": "text", "text": f"Assistant call failed: {result['error']}"}
        content = result.get("content")
        return {"type": "text", "text": str(content)}

    assistant = load_assistant(session, args.tenant_id, args.assistant_slug)
    if assistant:
        integ = assistant_to_config(assistant)
        result = call_assistant(
            integ,
            tenant_id=args.tenant_id,
            assistant_slug=args.assistant_slug,
            message=args.message,
            conversation_id=args.conversation_id,
            metadata=args.metadata,
        )
        if "error" in result:
            return {"type": "text", "text": f"Assistant call failed: {result['error']}"}
        content = result.get("content")
        return {"type": "text", "text": str(content)}

    return {"type": "text", "text": f"Assistant '{args.assistant_slug}' not found for tenant."}


@server.tool(
    name="invoke_assistant",
    description="Invoke an external assistant by tenant_id and slug.",
    schema=InvokeAssistantArgs.model_json_schema(),
)
async def invoke_assistant(params: Dict[str, Any]) -> Dict[str, Any]:
    args = InvokeAssistantArgs(**params)
    with SessionLocal() as session:
        return _invoke_assistant_logic(args, session)


def _make_dynamic_tool(assistant: Assistant):
    """
    Create a tool function bound to a specific assistant slug.
    Tool name: assistant_<slug>_chat
    """

    class FixedArgs(BaseModel):
        tenant_id: str = Field(..., description="Tenant identifier")
        conversation_id: Optional[str] = Field(None, description="Conversation id (optional)")
        message: str = Field(..., description="User message")
        metadata: Dict[str, Any] = Field(default_factory=dict, description="Optional metadata payload")

    tool_name = f"assistant_{assistant.slug}_chat"
    description = f"Invoke assistant '{assistant.slug}'"
    schema = FixedArgs.model_json_schema()

    async def tool_fn(params: Dict[str, Any]) -> Dict[str, Any]:
        args = FixedArgs(**params)
        with SessionLocal() as session:
            invoke_args = InvokeAssistantArgs(
                tenant_id=args.tenant_id,
                assistant_slug=assistant.slug,
                conversation_id=args.conversation_id,
                message=args.message,
                metadata=args.metadata,
            )
            return _invoke_assistant_logic(invoke_args, session)

    server.tool(name=tool_name, description=description, schema=schema)(tool_fn)
    _registered_tools.add(tool_name)


def register_dynamic_tools() -> None:
    """Register per-assistant tools for active playbook integrations, then assistants table."""
    with SessionLocal() as session:
        valid_integrations, errors = validate_integrations(session)
        for err in errors:
            logger.warning("Integration validation error: %s", err)

        # Playbook integrations
        for integ in valid_integrations:
            if integ.type != "assistant":
                continue
            tool_name = f"assistant_{integ.slug}_chat"
            if ALLOWED_TOOLS and tool_name not in ALLOWED_TOOLS:
                continue

            class FixedArgs(BaseModel):
                tenant_id: str = Field(..., description="Tenant identifier")
                conversation_id: Optional[str] = Field(None, description="Conversation id (optional)")
                message: str = Field(..., description="User message")
                metadata: Dict[str, Any] = Field(default_factory=dict, description="Optional metadata payload")

            description = f"Invoke assistant '{integ.slug}'"
            schema = FixedArgs.model_json_schema()

            async def tool_fn(params: Dict[str, Any], integ=integ):
                args = FixedArgs(**params)
                if integ.tenant_id and integ.tenant_id != args.tenant_id:
                    return {"type": "text", "text": f"Assistant '{integ.slug}' not available for tenant."}
                result = call_assistant(
                    integ,
                    tenant_id=args.tenant_id,
                    assistant_slug=integ.slug,
                    message=args.message,
                    conversation_id=args.conversation_id,
                    metadata=args.metadata,
                )
                if "error" in result:
                    return {"type": "text", "text": f"Assistant call failed: {result['error']}"}
                content = result.get("content")
                return {"type": "text", "text": str(content)}

            server.tool(name=tool_name, description=description, schema=schema)(tool_fn)
            logger.info("Registered assistant tool from playbook: %s", tool_name)
            _registered_tools.add(tool_name)

        # Legacy assistants table
        for assistant in list_active_assistants(session):
            if assistant.type != "assistant":
                continue
            try:
                if ALLOWED_TOOLS and f"assistant_{assistant.slug}_chat" not in ALLOWED_TOOLS:
                    continue
                _make_dynamic_tool(assistant)
                logger.info("Registered assistant tool: %s", assistant.slug)
            except Exception as exc:  # pragma: no cover
                logger.warning("Failed to register tool for %s: %s", assistant.slug, exc)

        # Native ToolRegistry tools (optional, filtered)
        try:
            descriptors = []
            try:
                descriptors = session.run_sync(lambda s: [])  # no-op to keep interface consistent
            except Exception:
                pass
            # Use native adapter directly
            import asyncio

            async def register_native():
                for descriptor in await _native_adapter.list_tools():
                    tool_name = descriptor.name
                    if ALLOWED_TOOLS and tool_name not in ALLOWED_TOOLS:
                        continue
                    if tool_name in _registered_tools:
                        continue

                    # Extract schema if available
                    input_schema = {}
                    if hasattr(descriptor.instance, "input_model"):
                        try:
                            input_schema = descriptor.instance.input_model.model_json_schema()
                        except Exception:
                            input_schema = {}

                    class NativeArgs(BaseModel):
                        payload: Dict[str, Any]
                        user_id: str
                        account_id: str
                        workspace_id: Optional[str] = None
                        playbook_id: Optional[str] = None
                        request_id: Optional[str] = None
                        locale: Optional[str] = None
                        row_context: Optional[Dict[str, Any]] = None

                    schema = NativeArgs.model_json_schema()
                    if input_schema:
                        schema["properties"]["payload"] = input_schema

                    async def tool_fn(params: Dict[str, Any], tool_name=tool_name):
                        args = NativeArgs(**params)
                        result = await _native_adapter.execute(
                            name=tool_name,
                            payload=args.payload,
                            user_id=args.user_id,
                            account_id=args.account_id,
                            workspace_id=args.workspace_id,
                            playbook_id=args.playbook_id,
                            request_id=args.request_id,
                            locale=args.locale,
                            row_context=args.row_context,
                        )
                        return {"type": "text", "text": str(result)}

                    server.tool(name=tool_name, description=descriptor.description, schema=schema)(tool_fn)
                    _registered_tools.add(tool_name)
                    logger.info("Registered native tool: %s", tool_name)

            asyncio.get_event_loop().run_until_complete(register_native())
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to register native tools: %s", exc)


def sse_route():
    """FastAPI route factory for SSE transport."""
    # Ensure dynamic tools are registered at startup
    register_dynamic_tools()
    if _registered_tools:
        logger.info("MCP tools registered: %s", sorted(_registered_tools))
    return sse_endpoint(server)


def refresh_tools():
    """Refresh dynamic tool registrations (additive; restart to remove)."""
    register_dynamic_tools()
    if _registered_tools:
        logger.info("MCP tools registered after refresh: %s", sorted(_registered_tools))
