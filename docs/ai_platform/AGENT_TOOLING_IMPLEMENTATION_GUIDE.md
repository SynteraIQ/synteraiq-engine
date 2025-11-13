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
  - Currently relies on session context only (read access is universal in the API layer).
- `ai_platform/agents/tools/proposals.py`
  - `ListProposalsTool` and `GetProposalDetailTool` wrap `CapExProposalService` queries.
  - Read access is universal (mirrors API behavior, no additional permission required).
- `ai_platform/agents/tools/registry.py`
  - Lazily constructs tool instances, enforces permissions via `PermissionService`, exposes `list_accessible_tools`, `describe_tool`, `execute`.
  - Returns JSON-schema metadata for prompt construction and UI hints.
- `core_platform/services/chat_service.py`
  - Lazy `ToolRegistry` accessor, context builder, accessible tool discovery, tool-aware prompt formatting.
  - `execute_tool` and `list_accessible_tools` methods provide a single entry point for routers or orchestration layers.

## API Surface Changes
- `GET /chat/tools`
  - Lists accessible tools for the current user/workspace.
  - Query params: optional `playbook_id`, `locale`.
  - Response: `count` + tool metadata (name, description, required permissions, input/output JSON schema).
- `POST /chat/tools/{tool_name}`
  - Executes a tool through `ChatService.execute_tool`.
  - Body contract (`ExecuteChatToolRequest`): `payload`, optional `playbook_id`, optional `locale`.
  - Error handling:
    - `403` for permission denials (`PERMISSION_DENIED`).
    - `404` for missing tools (`TOOL_NOT_FOUND`).
    - `422` for payload validation errors (`INVALID_PAYLOAD`).
    - `400` fallback for other execution errors.

## Data Contracts
- `ChatToolSchema`, `ListChatToolsResponse`
  - Describe tool metadata exposed to clients (names, permissions, JSON schema).
- `ExecuteChatToolRequest`, `ExecuteChatToolResponse`
  - Normalize tool execution requests/responses.
- Validators (`ChatValidator`):
  - `validate_tool_execution` ensures incoming payload matches `ExecuteChatToolRequest`.

## Prompt Integration
- `ChatService._format_tool_instructions` attaches tool catalog to conversation prompts.
- LLM receives JSON schema alongside descriptions to inform structured tool-calling in future iterations.

## Testing Expectations
- **Unit Tests**
  - Tool classes: validate service interactions, error propagation, permission list.
  - ToolRegistry: `execute`, `list_accessible_tools` scenarios (success, permission denied, unknown tool, validation failure).
- **API Integration Tests**
  - `GET /chat/tools`: success, invalid playbook ID, permission denied (mock registry), empty catalog.
  - `POST /chat/tools/{tool}`: success path, permission failure, invalid payload, missing tool, unexpected runtime error.
- **ChatService Tests**
  - Context builder exposes `tool_catalog` when tools available.
  - Prompt includes tool instructions.
  - `execute_tool` returns structured error codes.

## Operational Notes
- Permission enforcement done centrally through `PermissionService.check_permission`; tools remain read-only for now.
- `ToolRegistry` instantiates services per-request using the session injected into `ChatService` (AsyncSession requirement).
- Logging: tool listing and execution emit user/workspace metadata + tool name for audit trails.

## Follow-Up Work
1. Extend tool catalog:
   - Approvals (pending, approve/deny actions with additional safeguards).
   - Workflow insights (approval steps, status timelines).
2. Implement caching strategy for accessible tools if permission checks become hot paths.
3. Surface tool catalog in the UI and ensure frontend uses JSON schema for payload builders.
4. Evaluate structured tool-calling (OpenAI-style `tool_calls`) once LLM gateway JSON schema support stabilizes.

## Handoff Checklist for New Contributors
- Read `docs/ai_platform/AGENT_TOOLING_DESIGN.md` for vision/context.
- Familiarize with tool interfaces (`ai_platform/agents/tools/base.py`).
- For new tools:
  1. Implement `ToolInput`/`ToolOutput` models and `BaseTool` subclass.
  2. Register in `ToolRegistry` with required permissions.
  3. Add unit tests and extend API docs/test coverage as needed.
- Coordinate with frontend/API consumers for schema updates and sample payloads.

This guide should equip new developers to extend the agent tooling layer safely, add new tools, and maintain API integrations confidently.
