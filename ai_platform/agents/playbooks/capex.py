"""CapEx playbook agent coordinating CapEx-specific prompts."""

from __future__ import annotations

from typing import Optional, Sequence

from ai_platform.agents.playbook_agent import AgentHandleResult, PlaybookAgent
from ai_platform.agents.tools.registry import ToolRegistry


class CapExPlaybookAgent(PlaybookAgent):
    def __init__(self, registry: ToolRegistry):
        super().__init__(registry)

    def playbook_id(self) -> str:
        return "capex"

    def get_system_prompt(self) -> Sequence[str]:
        return [
            "CapEx assistant guidance:",
            "• Use `list_proposals` for pending, approved, rejected, or draft proposal queries.",
            "• Use `list_approvals` for approvals assigned to the user or overall approval backlog.",
            "• Use `list_aop_projects` for AOP project lookups and filtering by fiscal year or department.",
            "• Use `get_aop_project_status_summary` when the user wants an overall project status summary or health check.",
            "• Use `list_workspace_projects` for quick project rosters with budget context.",
            "• Use `get_project_budget` to dive into the budget breakdown for a specific project.",
            "• Use `get_department_budget` when the user asks about department-level allocations.",
            "• Use `get_workspace_budget_summary` for total budget vs spend across the workspace.",
            "• Use `get_budget_summary` when the user asks about budget allocations or utilization by department.",
            "• Use `list_budget_movements` for recent budget transfers/reservations on proposals.",
            "• Use `get_aop_upload_history` to review the status of uploaded AOP budget files.",
            "• Use `list_approval_matrices` when the user asks about approval configurations.",
            "If workspace context is missing, default to account-level scope; status keywords should map to service-friendly values (pending→pending_approval).",
        ]

    async def maybe_handle(
        self,
        message: str,
        *,
        user_id,
        account_id,
        workspace_id,
        playbook_id=None,
        locale=None,
        request_id=None,
    ) -> Optional[AgentHandleResult]:
        tool_context = self._registry.build_tool_context(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
            request_id=request_id,
        )

        special = await self._handle_pending_approvals(message, tool_context)
        if special:
            return special

        return await super().maybe_handle(
            message,
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
            request_id=request_id,
        )

    async def _handle_pending_approvals(self, message: str, tool_context) -> Optional[AgentHandleResult]:
        lower = message.lower()
        if "pending" not in lower or "approval" not in lower or "project" not in lower:
            return None

        project_term = _extract_term_after(message, "project")
        payload = {"status": "pending_approval"}
        if project_term:
            payload["search_term"] = project_term

        approvals_tool = self._registry.get_tool_instance("list_approvals")
        approvals_raw = await self._registry.execute("list_approvals", payload, tool_context)
        approvals_text = approvals_tool.render_result(approvals_raw)
        if not approvals_text:
            return None

        message_lines = [approvals_text]

        if project_term:
            proposals_tool = self._registry.get_tool_instance("list_proposals")
            proposals_raw = await self._registry.execute(
                "list_proposals",
                {"status": "pending_approval", "search_term": project_term},
                tool_context,
            )
            proposals_text = proposals_tool.render_result(proposals_raw)
            if proposals_text:
                message_lines.extend(["", "Related proposals:", proposals_text])

        return AgentHandleResult(
            message="\n".join(message_lines),
            metadata={
                "tools": ["list_approvals", "list_proposals"],
                "auto_generated": True,
            },
        )


def _extract_term_after(text: str, keyword: str) -> Optional[str]:
    lower = text.lower()
    idx = lower.find(keyword)
    if idx == -1:
        return None

    tail = text[idx + len(keyword) :].strip(" :,-\n\t")
    if not tail:
        return None

    tokens = tail.split()
    collected: list[str] = []
    for token in tokens:
        clean = token.strip(",.;:\n")
        if not clean:
            continue
        if clean.lower() in {"pending", "approvals", "approval", "for", "with", "and"}:
            break
        collected.append(clean)
        if len(collected) >= 3:
            break

    return " ".join(collected) if collected else None
