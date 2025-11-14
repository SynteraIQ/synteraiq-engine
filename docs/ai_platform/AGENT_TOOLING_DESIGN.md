## Agent Tooling Architecture

### Goals
- Give SynteraIQ agents (chat, approvals, autofill) a clean, testable way to invoke domain services through the refactored LLM gateway.
- Preserve clean-architecture boundaries: tools call application/domain services, never repositories.
- Set up an approach that can scale to a richer agent framework (Autogen, Agno, etc.) without reworking business logic.

### High-Level Layout
```
ai_platform/
  agents/
    config/
      agent_profiles.py         # declarative capabilities per agent
    tools/
      base.py                   # Tool protocol, context definitions, shared errors
      registry.py               # ToolRegistry + dependency injection helpers
      budget.py                 # Budget queries/mutations
      proposals.py              # Proposal + approval operations
      workflows.py              # (future) workflow insights, approval steps, etc.
```

- **Tools** wrap specific domain use cases (e.g., list proposals, fetch budget summary).
- **Registry** wires concrete tools together and exposes metadata.
- **Profiles** define which tools each agent can access; also drive prompt hints and UI.

### Tool Contract
```python
class ToolInput(BaseModel):
    ...

class ToolOutput(BaseModel):
    ...

class Tool(Protocol):
    name: str
    description: str
    input_model: Type[ToolInput]
    output_model: Type[ToolOutput]

    async def run(self, payload: ToolInput, context: ToolContext) -> ToolOutput:
        ...
```

- `ToolContext` carries current user, tenant, request id, and other metadata required for RBAC/audit.
- Each concrete tool is thin glue around an existing service call (e.g., `BudgetQueryService.list_allocations`).

### Registry & Dependency Injection
```python
class ToolRegistry:
    def __init__(..., proposal_service: CapExProposalService, ...):
        self._tools = {
            "list_proposals": ListProposalsTool(proposal_service),
            "get_budget_summary": GetBudgetSummaryTool(budget_query_service),
        }

    def get(self, name: str) -> Tool:
        return self._tools[name]

    def available_tools(self) -> Dict[str, ToolMeta]:
        ...
```

- Instantiated lazily inside chat/approval services (mirrors existing lazy DI patterns).
- `ToolMeta` holds description and parameter spec to surface in prompts/UI.

### Agent Profiles
```python
AGENT_PROFILES = {
    "capex_chat": {
        "tools": ["list_proposals", "get_proposal_detail", "get_budget_summary"],
        "default_prompt": "...",
    },
    "autofill": {
        "tools": [],
    },
}
```

- Keeps prompts/tool selection declarative.
- Lets us generate documentation or UI from the same source.

### Chat Service Integration
1. Add `self.tool_registry` lazy property in `ChatService`.
2. Inject tool metadata into the LLM prompt (describe available tools for grounded answers).
3. Provide an explicit HTTP endpoint (e.g., `POST /chat/tools/{tool_name}`) so the frontend can invoke tools directly.
4. Later, enable structured tool-calling by letting the LLM return `{ "tool": "...", "params": {...} }` and executing through the registry.

### Initial Tool Inventory
**Budget**
- `GetBudgetSummaryTool` → `BudgetQueryService.list_allocations`.
- `GetCrossUtilizationStatusTool` → cross-utilization service/query.
- (Future) `ReserveBudgetTool` → `BudgetMutationService.reserve_proposal_budget`.

**Proposals**
- `ListProposalsTool` → `CapExProposalService.list_proposals`.
- `GetProposalDetailTool` → proposal query service.
- `SubmitProposalTool` / `WithdrawProposalTool` (with status validation).

**Workflows** (future)
- `GetApprovalStepsTool` → `ApprovalQueryService` + `WorkflowQueryService`.

Each tool returns UI-friendly JSON (title, status, amounts, next actions, links).

### Testing Strategy
- Unit tests per tool verifying the correct service interaction given a `ToolContext`.
- Endpoint-level tests for `POST /chat/tools/{name}` to ensure payload validation and RBAC.
- Chat service tests verifying tool metadata is present in prompts and fallback flows remain intact.

### Relationship with LLM Gateway
- Tools intentionally live **outside** the gateway. The gateway focuses on prompt execution, routing, and structured output parsing.
- Tools are part of the agent layer (`ai_platform/agents/tools`), where they can tie LLM output to domain services.
- This separation keeps the gateway reusable and domain-agnostic, while tools stay domain-specific.

### Future Scalability
- Because tools expose well-defined `run()` methods with typed inputs/outputs, adopting an orchestration framework later is straightforward: we can plug the registry into Autogen/Agno/OpenAI tool-calling without rewriting business logic.
- Agent profiles and tool metadata can double as documentation or template generation.
- For distributed workloads, we can evolve tool execution to enqueue jobs (Celery/Temporal) without altering the tool interface.

### Next Implementation Steps
1. ✅ Scaffold `ai_platform/agents/tools/base.py` + `registry.py`.
2. ✅ Implement `budget.py` and `proposals.py` with the initial tool set.
3. ✅ Wire `ToolRegistry` into `ChatService`, surface tool metadata in prompts, and expose execution helpers.
4. ✅ Add `/chat/tools/{tool_name}` endpoint with request/response validation and coverage for permission errors.
5. Add broader tool catalog (approvals, workflow insights), expand automated tests, and document API examples for frontend integration.

This approach gives us immediate functionality for the chat/approval agent while keeping the door open to more advanced agent frameworks when the product needs them.

## Agent Development Patterns Overview

To keep future decisions aligned, here’s a summary of the main ways we can build agents and how they map to SynteraIQ.

| Pattern | Description | Pros | Cons | Typical Use | Notes for SynteraIQ |
| --- | --- | --- | --- | --- | --- |
| Prompt-Only | LLM answers directly from prompt context | Simple, no infra | Ungrounded responses, no actions | Quick prototypes | Already surpassed for CapEx |
| Prompt + Retrieval (RAG) | Retrieve documents and append to prompt | Grounded answers, scales with KB | Read-only, needs good indexing | Ask-IQ | Keep for knowledge lookups |
| Tool-Driven | LLM invokes explicit tools/services | Executes real actions, testable | Requires tool registry | Chat router, approvals | Current roadmap (`ai_platform.agents.tools`) |
| Framework-Based | Autogen/Agno/OpenAI tool-calling orchestrates tools | Advanced planning, multi-step | Heavier dependencies, less control | Complex workflows | Revisit later using the same tools |
| MCP / External Server | Expose tools over Model Context Protocol | Standard interface, IDE friendly | Requires MCP server & auth | External integrations | Registry can power MCP when we need it |
| Hybrid Orchestration | Combine tools + RAG + workflow engines | Handles multi-step, long-running tasks | Most complex to operate | Temporal-backed automations | Align with existing Temporal usage |

### Strategic Guidance
- **Today:** Focus on the tool-driven approach for CapEx chat/approval agents.
- **Knowledge Retrieval:** Continue using RAG for Ask-IQ style questions.
- **Future Frameworks:** Keep the tool registry framework-agnostic so Autogen/Agno/MCP can plug in with minimal effort.
- **Workflow Integration:** For long-running, stateful tasks, blend tool invocations with Temporal activities.

With this layered strategy documented, new contributors can see why tools live in the platform layer, how the LLM gateway stays domain-agnostic, and how we can scale into richer agent ecosystems over time.


