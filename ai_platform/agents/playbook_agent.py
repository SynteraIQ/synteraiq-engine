"""Playbook agent infrastructure for domain-specific chat behavior."""

from __future__ import annotations

from dataclasses import dataclass
from abc import ABC, abstractmethod
from typing import Optional, Sequence, Dict, Any
from uuid import UUID

from ai_platform.agents.tools.base import BaseTool
from ai_platform.agents.tools.registry import ToolRegistry


@dataclass
class AgentHandleResult:
    message: str
    metadata: Optional[Dict[str, Any]] = None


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
            rendered = tool.render_result(raw_result)
            if rendered:
                return AgentHandleResult(
                    message=rendered,
                    metadata={"tool": tool.name, "auto_generated": True},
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
