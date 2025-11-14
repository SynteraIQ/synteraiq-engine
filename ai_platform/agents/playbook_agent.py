"""Playbook agent infrastructure for domain-specific chat behavior."""

from __future__ import annotations

from dataclasses import dataclass
from abc import ABC, abstractmethod
from typing import Optional, Sequence, Dict, Any
from uuid import UUID
import logging

from ai_platform.agents.tools.base import BaseTool
from ai_platform.agents.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


@dataclass
class AgentHandleResult:
    message: str
    metadata: Optional[Dict[str, Any]] = None
    dynamic_components: Optional[list[Dict[str, Any]]] = None


class PlaybookAgent(ABC):
    """Base interface for playbook-specific chat orchestration."""

    def __init__(self, registry: ToolRegistry):
        self._registry = registry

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
    ) -> Optional[AgentHandleResult]:
        context = self._registry.build_tool_context(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
            request_id=request_id,
        )

        for tool in await self._registry.list_accessible_tool_instances(context):
            payload = tool.match_intent(message)
            if payload is None:
                continue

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
                logger.info(
                    f"🎯 PLAYBOOK_AGENT: Creating AgentHandleResult with dynamic_components",
                    extra={
                        "tool_name": tool.name,
                        "dynamic_components_extracted": dynamic_components,
                        "dynamic_components_count": len(dynamic_components) if isinstance(dynamic_components, list) else 0,
                    }
                )
                return AgentHandleResult(
                    message=rendered,
                    metadata={"tool": tool.name, "auto_generated": True},
                    dynamic_components=dynamic_components,
                )
        return None


class DefaultPlaybookAgent(PlaybookAgent):
    def playbook_id(self) -> str:
        return "default"


class PlaybookAgentRegistry:
    def __init__(self, registry: ToolRegistry):
        self._registry = registry
        self._agents: dict[str, PlaybookAgent] = {
            "default": DefaultPlaybookAgent(registry),
        }

    def register(self, agent: PlaybookAgent) -> None:
        self._agents[agent.playbook_id()] = agent

    def get(self, playbook_id: Optional[str]) -> PlaybookAgent:
        key = playbook_id or "default"
        return self._agents.get(key, self._agents["default"])
