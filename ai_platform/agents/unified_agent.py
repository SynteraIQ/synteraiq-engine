"""
UnifiedAgent - Account-level agent that orchestrates all playbooks and tools.

This agent provides account-level chat functionality with access to all tools
(platform + all playbooks). In the future, it will route through MCP Gateway
to orchestrate MCP servers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Dict, Any
from uuid import UUID
import logging

from ai_platform.agents.playbook_agent import AgentHandleResult
from ai_platform.agents.tools.registry import ToolRegistry
from ai_platform.agents.tools.base import ToolContext
from ai_platform.agents.tool_selector import ToolSelector

logger = logging.getLogger(__name__)


class UnifiedAgent:
    """
    Account-level agent that orchestrates all playbooks and tools.

    This agent:
    - Operates at account-level scope (workspace_id=null)
    - Has access to all tools (platform + all playbooks) via ToolRegistry
    - Future: Will route through MCP Gateway → SynteraIQ MCP Server → Agents
    """

    def __init__(self, tool_registry: ToolRegistry):
        self._registry = tool_registry
        self._tool_selector = ToolSelector(tool_registry)

    async def handle(
        self,
        message: str,
        *,
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        locale: Optional[str] = None,
        request_id: Optional[str] = None,
        row_context: Optional[Dict[str, Any]] = None,
    ) -> Optional[AgentHandleResult]:
        """
        Handle a message with access to all tools.

        Args:
            message: User's message
            user_id: User ID
            account_id: Account ID
            workspace_id: Optional workspace ID (typically None for account-level)
            locale: Optional locale
            request_id: Optional request ID for tracing
            row_context: Optional row context for disambiguation

        Returns:
            AgentHandleResult if handled, None otherwise
        """
        context = self._registry.build_tool_context(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,  # Typically None for account-level
            playbook_id=None,  # UnifiedAgent is not tied to a specific playbook
            locale=locale,
            request_id=request_id,
            row_context=row_context,
        )

        # Use LLM-based tool selection (provider-agnostic via LLM Gateway)
        # Future: Route through MCP Gateway → MCP Server → Agents
        conversation_id = f"unified_{user_id}_{account_id}"
        selection_result = await self._tool_selector.select_tool(
            message=message,
            context=context,
            conversation_id=conversation_id,
        )

        if selection_result:
            tool, payload, confidence = selection_result
            logger.info(
                f"🎯 LLM selected tool: {tool.name}",
                extra={
                    "tool_name": tool.name,
                    "confidence": confidence,
                    "agent": "unified",
                    "user_id": str(user_id),
                    "request_id": request_id,
                }
            )

            raw_result = await self._registry.execute(tool.name, payload, context)
            logger.info(
                f"🔧 UNIFIED_AGENT: Received raw_result from registry",
                extra={
                    "tool_name": tool.name,
                    "raw_result_keys": list(raw_result.keys()) if isinstance(raw_result, dict) else [],
                    "has_dynamic_components": "dynamic_components" in raw_result if isinstance(raw_result, dict) else False,
                }
            )
            rendered = tool.render_result(raw_result)
            if rendered:
                dynamic_components = raw_result.get("dynamic_components", [])
                applied_filters = raw_result.get("applied_filters")
                logger.info(
                    f"🎯 UNIFIED_AGENT: Creating AgentHandleResult with dynamic_components",
                    extra={
                        "tool_name": tool.name,
                        "dynamic_components_extracted": dynamic_components,
                        "dynamic_components_count": len(dynamic_components) if isinstance(dynamic_components, list) else 0,
                        "applied_filters": applied_filters,
                    }
                )
                return AgentHandleResult(
                    message=rendered,
                    metadata={"tool": tool.name, "auto_generated": True, "agent": "unified"},
                    dynamic_components=dynamic_components,
                    applied_filters=applied_filters,
                )
        return None

