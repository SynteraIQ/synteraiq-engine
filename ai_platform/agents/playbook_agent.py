"""Playbook agent infrastructure for domain-specific chat behavior."""

from __future__ import annotations

from dataclasses import dataclass
from abc import ABC, abstractmethod
from typing import Optional, Sequence, Dict, Any
from uuid import UUID
import logging

from ai_platform.agents.tools.base import BaseTool
from ai_platform.agents.tools.registry import ToolRegistry
from ai_platform.agents.tool_selector import ToolSelector

logger = logging.getLogger(__name__)


@dataclass
class AgentHandleResult:
    message: str
    metadata: Optional[Dict[str, Any]] = None
    dynamic_components: Optional[list[Dict[str, Any]]] = None
    applied_filters: Optional[Dict[str, Any]] = None  # For filter chips display


class PlaybookAgent(ABC):
    """Base interface for playbook-specific chat orchestration."""

    def __init__(self, registry: ToolRegistry):
        self._registry = registry
        self._tool_selector = ToolSelector(registry)

    @abstractmethod
    def playbook_id(self) -> str:
        """Return the playbook identifier this agent handles."""

    def get_system_prompt(self) -> Sequence[str]:
        return []

    async def maybe_handle(
        self,
        message: str,
        *,
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID],
        playbook_id: Optional[UUID] = None,
        locale: Optional[str] = None,
        request_id: Optional[str] = None,
        row_context: Optional[Dict[str, Any]] = None,
    ) -> Optional[AgentHandleResult]:
        context = self._registry.build_tool_context(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
            request_id=request_id,
            row_context=row_context,
        )

        # Use LLM-based tool selection (provider-agnostic via LLM Gateway)
        conversation_id = f"playbook_{self.playbook_id()}_{user_id}_{workspace_id or 'account'}"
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
                    "playbook_id": self.playbook_id(),
                    "user_id": str(user_id),
                    "request_id": request_id,
                }
            )

            raw_result = await self._registry.execute(tool.name, payload, context)
            logger.info(
                f"🔧 PLAYBOOK_AGENT: Received raw_result from registry",
                extra={
                    "tool_name": tool.name,
                    "raw_result_keys": list(raw_result.keys()) if isinstance(raw_result, dict) else [],
                    "has_dynamic_components": "dynamic_components" in raw_result if isinstance(raw_result, dict) else False,
                    "dynamic_components": raw_result.get("dynamic_components") if isinstance(raw_result, dict) else None,
                }
            )
            rendered = tool.render_result(raw_result)
            if rendered:
                dynamic_components = raw_result.get("dynamic_components", [])
                applied_filters = raw_result.get("applied_filters")  # Extract from tool output
                logger.info(
                    f"🎯 PLAYBOOK_AGENT: Creating AgentHandleResult with dynamic_components",
                    extra={
                        "tool_name": tool.name,
                        "dynamic_components_extracted": dynamic_components,
                        "dynamic_components_count": len(dynamic_components) if isinstance(dynamic_components, list) else 0,
                        "applied_filters": applied_filters,
                    }
                )
                return AgentHandleResult(
                    message=rendered,
                    metadata={"tool": tool.name, "auto_generated": True},
                    dynamic_components=dynamic_components,
                    applied_filters=applied_filters,
                )
        return None


class PlatformAgent(PlaybookAgent):
    """Platform agent providing core platform management capabilities.

    This agent handles account-level and workspace-level queries for platform
    tools (users, roles, departments, audit logs, permissions). It is distinct
    from playbook-specific agents (e.g., CapExPlaybookAgent).
    """

    def playbook_id(self) -> str:
        return "platform"

    def get_system_prompt(self) -> Sequence[str]:
        return [
            "General platform management assistant:",
            "• Use `list_users` when asked about users, employees, or people in the system",
            "• Use `get_user_detail` for specific user information including their roles and permissions",
            "• Use `list_roles` when asked about available roles or permissions in the system",
            "• Use `get_role_detail` to see what permissions a role includes",
            "• Use `get_user_roles` to check what roles a specific user has",
            "• Use `list_departments` when asked about organizational structure or departments",
            "• Use `get_department_detail` for information about a specific department and its members",
            "• Use `get_department_members` to see who works in a department",
            "• Use `list_workspaces` when asked about available workspaces or projects",
            "• Use `get_workspace_detail` for detailed workspace information",
            "• Use `query_audit_logs` for security audits, compliance checks, or activity tracking",
            "• Use `get_user_activity` to see what a specific user has been doing",
            "• Use `check_user_permissions` to verify what a user can access",
            "• Use `list_permissions` to show all available permissions in the system",
            "",
            "Filter extraction guidelines:",
            "• Extract filters from natural language: 'active users' → status:active, 'in Engineering' → department:Engineering",
            "• Support refinement: 'now show only X' adds filters, 'remove X filter' removes them",
            "• Status values for users: active, inactive, pending, suspended",
            "• All tools return applied filters for UI display as removable chips",
            "",
            "For domain-specific queries (like CapEx proposals or budgets), those are handled by specialized playbook agents.",
        ]


class PlaybookAgentRegistry:
    def __init__(self, registry: ToolRegistry):
        self._registry = registry
        self._agents: dict[str, PlaybookAgent] = {
            "platform": PlatformAgent(registry),
        }

    def register(self, agent: PlaybookAgent) -> None:
        self._agents[agent.playbook_id()] = agent

    def get(self, playbook_id: Optional[str]) -> PlaybookAgent:
        # Default to platform agent if playbook_id is None or not found
        key = playbook_id or "platform"
        return self._agents.get(key, self._agents["platform"])
