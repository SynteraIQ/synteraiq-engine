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
            "• `list_proposals` when the user references proposals (pending, approved, rejected, draft, or created-by-me).",
            "• `get_proposal_detail` when the user asks about a specific proposal's details and you know its id or proposal number (e.g., CEO_OFFICE-2025-006).",
            "• `list_approvals` for any request about approvals, queues, or \"my approvals\" (non-workflow questions).",
            "• `list_aop_projects` to show AOP project rosters, optionally filtered by search, department, or fiscal year.",
            "• `get_aop_project_status_summary` when users ask about overall project status/health or portfolio performance.",
            "• `list_workspace_projects` for quick workspace-specific project tables with budget context.",
            "• `get_project_budget` to drill into a specific project's budget, spend, and remaining balance.",
            "• `get_department_budget` when users mention department-level budgets or allocations.",
            "• `get_workspace_budget_summary` for workspace-wide totals (budget vs spend vs remaining) and status breakdowns.",
            "• `get_budget_summary` when discussing annual budget allocations or utilization by year/department.",
            "• `list_budget_movements` to explain budget transfers, reservations, or reallocations.",
            "• `get_aop_upload_history` for questions about AOP budget file uploads or their outcomes.",
            "• `list_approval_matrices` to describe approval configuration/matrix details.",
            "",
            "Filter extraction guidelines:",
            "• Extract filters from natural language: 'active' → status:active, 'in Engineering' → department:Engineering",
            "• Support refinement: 'now show only X' adds filters, 'remove X filter' removes them",
            "• Status values: pending_approval, approved, rejected, draft, on_hold, cancelled",
            "• All tools return applied filters for UI display as removable chips",
            "",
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
            # Try to pass row context if present in message context downstream.
            # The ChatService will add it into the 'context' dict passed to agents.
            row_context=(None),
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
