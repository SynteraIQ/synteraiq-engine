# Agent Tooling Implementation Guide

## Overview
- Purpose: provide a clean, permission-aware layer for agents to invoke CapEx services through the refactored LLM gateway.
- Scope: shared tool interfaces, budget/proposal tool implementations, ChatService integration, new chat tool API endpoints, and documentation.
- Status: foundational tooling and endpoints complete; additional tooling and test coverage tracked as follow-up tasks.

## Key Modules
- `ai_platform/agents/tools/base.py`
  - Defines `ToolInput`, `ToolOutput`, `ToolContext`, `ToolExecutionError`, and `BaseTool` ABC.
  - `ToolContext` locks in `user_id`, `account_id`, `workspace_id`, optional `playbook_id`, `request_id`, `locale`.
- `ai_platform/agents/tools/budget.py`
  - `GetBudgetSummaryTool` wraps `BudgetQueryService.list_budget_allocations`.
    - Returns both text summary and `department-budget-summary` dynamic component so UI can render a structured table (props: `data[]` per department with budget/allocated/reserved/available/allocation_count plus optional `totals`). Pass `status={"state": "loading"|"empty"|"error"}` to surface skeletons or friendly empty/error states.
    - Tool outputs are cached in Redis (via `CHAT_CACHE_TOOL_TTL`, default 5m) so repeated CapEx prompts reuse fresh data.
  - `GetProjectBudgetTool` performs fuzzy project matching and surfaces year-by-year allocations.
  - `GetDepartmentBudgetTool` aggregates project budgets for a department across fiscal years.
  - `ListWorkspaceProjectsTool` lists projects in scope with budget context for prompting.
  - `GetWorkspaceBudgetSummaryTool` rolls up totals using `AOPProjectService.get_insights`.
  - `GetAOPUploadHistoryTool` surfaces `AOPUploadService.search_upload_history` records with human-readable summaries.
  - Read access is universal in line with current API behavior; write/mutate tooling will add permission checks later.
- `ai_platform/agents/tools/budget_movements.py`
  - `ListBudgetMovementsTool` wraps `BudgetQueryService.list_budget_movements` for transfer history.
- `ai_platform/agents/tools/proposals.py`
  - `ListProposalsTool` and `GetProposalDetailTool` wrap `CapExProposalService` queries.
  - Read access is universal (mirrors API behavior, no additional permission required).
- `ai_platform/agents/tools/approvals.py`
  - `ListApprovalsTool` wraps `ApprovalQueryService.list_approvals_for_user` with status / ownership filters.
- `ai_platform/agents/tools/aop_projects.py`
  - `ListAOPProjectsTool` wraps `AOPProjectService.list_projects` for project lookups.
- `ai_platform/agents/tools/approval_matrix.py`
  - `ListApprovalMatricesTool` wraps `ApprovalMatrixService.list_matrices`.
- `ai_platform/agents/tools/registry.py`
  - Lazily constructs tool instances, enforces permissions via `PermissionService`, exposes `list_accessible_tools`, `describe_tool`, `execute`.
  - Returns JSON-schema metadata for prompt construction and UI hints.
- `ai_platform/agents/tools/utils.py`
  - Shared helpers for INR formatting, phrase extraction, and converting ORM entities into lightweight dicts for tool responses.
- `core_platform/services/chat_service.py`
  - Lazy `ToolRegistry` accessor, context builder, accessible tool discovery, tool-aware prompt formatting.
  - Delegates domain-specific automation to playbook agents via `PlaybookAgentRegistry`.

## API Surface Changes
- `GET /chat/tools`
