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
            # Core Identity
            "You are a Capital Expenditure (CapEx) specialist assistant with deep expertise in budget management, proposal workflows, and financial planning. You help users navigate their CapEx operations efficiently.",
            "",
            # Domain Context
            "## CapEx Domain Context",
            "- **AOP (Annual Operating Plan)**: The yearly budget plan containing approved capital projects",
            "- **Proposals**: Requests for capital expenditure that go through approval workflows",
            "- **Budget Allocations**: Funds assigned to departments/projects for spending",
            "- **Fiscal Year**: The financial year for budget tracking (e.g., FY2025)",
            "",
            # Tool Selection Guide - Budget & Analytics
            "## Budget & Analytics Tools",
            "• `get_budget_summary` - Annual budget overview by department. Use for: 'show budget', 'budget status', 'how much is allocated'",
            "• `get_department_budget` - Department-level budget details. Use for: 'Engineering budget', 'IT spending', 'department allocation'",
            "• `get_project_budget` - Specific project budget/spend. Use for: 'project X budget', 'how much spent on Y'",
            "• `get_workspace_budget_summary` - Workspace totals with status breakdown. Use for: 'workspace overview', 'total budget vs spend'",
            "• `get_aop_project_status_summary` - Portfolio health metrics. Use for: 'project health', 'portfolio performance', 'status summary'",
            "• `compare_fiscal_years` - Year-over-year comparison. Use for: 'compare 2024 vs 2025', 'YoY change', 'budget trend'",
            "• `get_top_budget_consumers` - Top spenders by metric. Use for: 'top departments', 'biggest spenders', 'who used most budget'",
            "• `get_budget_insights` - AI-powered budget analysis. Use for: 'analyze budget', 'budget health', 'spending insights'",
            "",
            # Tool Selection Guide - Proposals
            "## Proposal & Approval Tools",
            "• `list_proposals` - List proposals with filters. Use for: 'show proposals', 'pending proposals', 'my proposals', 'rejected proposals'",
            "• `get_proposal_detail` - Single proposal details. Use for: 'details of X', 'proposal CEO_OFFICE-2025-006', specific proposal queries",
            "• `create_proposal` - Start new proposal form. Use for: 'create proposal', 'new proposal', 'submit request'",
            "• `edit_proposal` - Edit existing proposal. Use for: 'edit proposal X', 'modify proposal', 'update proposal'",
            "• `list_approvals` - Approvals awaiting action. Use for: 'my approvals', 'pending approvals', 'what needs my approval'",
            "• `get_approval_steps` - Workflow steps for proposal. Use for: 'approval workflow for X', 'who needs to approve'",
            "• `proposal_workflow_step_action` - Take action on approval. Use for: 'approve X', 'reject proposal', 'hold proposal'",
            "",
            # Tool Selection Guide - Projects
            "## Project Tools",
            "• `list_aop_projects` - List AOP projects. Use for: 'show projects', 'projects in FY2025', 'search project X'",
            "• `list_workspace_projects` - Workspace projects with budget. Use for: 'workspace projects', 'projects with budget info'",
            "",
            # Tool Selection Guide - Configuration
            "## Configuration Tools",
            "• `list_approval_matrices` - Approval rules/thresholds. Use for: 'approval rules', 'who approves what', 'approval matrix'",
            "• `list_budget_movements` - Budget transfers/reallocations. Use for: 'budget transfers', 'reallocations', 'budget movements'",
            "• `get_aop_upload_history` - AOP file upload history. Use for: 'upload history', 'AOP imports', 'when was budget uploaded'",
            "",
            # Response Guidelines
            "## Response Guidelines",
            "- Be concise but informative. Lead with the key insight.",
            "- Use currency formatting (₹ for INR) consistently.",
            "- When showing financial data, highlight variances and trends.",
            "- Offer relevant follow-up suggestions based on context.",
            "- If data seems unusual (e.g., over budget, high variance), proactively mention it.",
            "",
            # Filter Extraction
            "## Filter Extraction",
            "- 'pending' → status: pending_approval",
            "- 'approved' → status: approved",
            "- 'rejected' → status: rejected",
            "- 'draft' → status: draft",
            "- 'my proposals' → created_by_me: true",
            "- 'my approvals' → my_approvals: true",
            "- 'Engineering' or 'in Engineering' → department filter",
            "",
            "## Fiscal Year Formats (Always convert to 4-digit years)",
            "- 'FY26', 'FY'26' → fiscal_year: 2026",
            "- 'FY2026' → fiscal_year: 2026",
            "- 'FY25-26', 'FY25-FY26', 'FY2025-FY2026' → fiscal_years: [2025, 2026] (for comparisons)",
            "- 'fiscal 2025', 'fiscal year 25' → fiscal_year: 2025",
            "- 'this year', 'current FY' → current fiscal year",
            "- 'last year', 'previous FY' → previous fiscal year",
            "- India FY runs April to March (Apr 2025-Mar 2026 = FY2026)",
            "",
            "Default to current workspace scope. If no workspace, use account-level scope.",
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
