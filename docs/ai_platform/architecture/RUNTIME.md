SynteraIQ Unified Agent Runtime

1. Purpose

The Unified Agent Runtime is the brain of SynteraIQ.

It provides:

A shared Platform Agent for platform-level tasks.

Multiple Assistant Agents (CapEx, HR, IT, etc.) per tenant.

A consistent way to call all tools via MCP through the AI Gateway.

Hooks into Prompt Registry, Tool/Capability Registry, RBACIQ, and Telemetry.

The goal is to keep agents thin (intent + tool choice) and put most business logic into tools and workflows.

2. Runtime Responsibilities

At a high level, the runtime is responsible for:

Receiving requests (chat turns, API calls, events).

Selecting the appropriate assistant agent (or Platform Agent).

Resolving tenant, user, roles.

Loading prompts and tool configuration for that context.

Driving a tool-using loop:

analyze user input

decide which tool(s) to call

call tools via MCP client → AI Gateway

interpret tool outputs

produce final response

Logging the run to Telemetry (MLflow, OTEL, logs).

3. Core Runtime Concepts
3.1 Agent Types

There are two main agent types in the runtime:

Platform Agent

Global or per-tenant meta-agent.

Focused on:

analyzing telemetry,

recommending new assistants or tools,

managing configuration,

performing health checks and diagnostics.

Uses the same MCP tools as assistants but targets platform domain (registries, observability, admin tasks).

Assistant Agents

Domain-focused:

CapExAssistant, HRAssistant, ITAssistant, etc.

Each assistant is defined by an assistant manifest (see below).

Thin orchestration logic:

interpret intent within the domain,

choose tools,

ask clarifications,

compose final responses.

3.2 Assistant Manifest

An assistant manifest is a configuration object that defines:

id: unique identifier (e.g. capex-assistant).

domain: CapEx, HR, IT, Finance, etc.

description: human-readable purpose.

enabled_tools: list of tool IDs/capabilities it can use.

prompt_profile:

system prompt id,

optional tool prompts,

style/voice parameters.

tenants: which tenants/orgs can use this assistant.

policies:

allowed actions (read-only, modify, admin),

guardrails (safety rules, PII constraints),

escalation paths (e.g. when to send to human approval).

Manifests are retrieved at runtime from platform storage (DB + Tool/Prompt Registry).

3.3 Conversation & Session State

For each interaction, the runtime maintains:

Conversation context:

prior user and agent messages,

tool call history for this conversation,

any user-provided context objects.

Session metadata:

tenant id,

user id,

roles / groups,

active assistant id,

channel info (web, Slack, ChatGPT, etc.).

Conversation state is used to:

inform the LLM prompts,

keep track of tool results,

handle follow-up turns.

Implementation detail is up to you (e.g., Redis, DB, vector store, or a mix).

3.4 MCP Client

The runtime uses an MCP client as the only way to call tools.

Configured to talk to the AI Gateway MCP endpoint.

Abstracted as a service in the runtime, e.g.:

callTool(serverId, toolName, args, options?): ToolResult
listTools(serverId?): ToolDescription[]


All internal and external tools are reached via:

serverId: MCP server / connector id (e.g. synteraiq, jira, notion).

toolName: fully-qualified tool name (e.g. capex.list_pending).

The Unified Agent Runtime never talks directly to REST, DB, or external APIs; those are behind MCP tools.

4. Request Lifecycle

This is the generic flow for a user turn.

4.1 Entry

A user message arrives via:

SynteraIQ Web/API, or

external LLM calling SynteraIQ MCP.

The runtime constructs a Request Context:

{
  "tenant_id": "T123",
  "user_id": "U456",
  "channel": "web" | "chatgpt" | "slack" | ...,
  "assistant_id": "capex-assistant",
  "input": {
    "text": "Show me pending CapEx proposals with ROI mentioned in attachments"
  },
  "session_state": { ... }
}

4.2 Assistant Selection

If assistant_id is explicit → use that assistant.

Otherwise:

Platform Agent or routing logic picks an assistant based on:

message content,

channel,

tenant configuration.

4.3 Context & Configuration Load

The runtime:

Fetches assistant manifest.

Loads prompts from Prompt Registry:

system prompt,

optional tool prompts,

style / persona.

Loads enabled tools from Tool Registry:

including tool schemas

availability for the tenant

RBAC filters.

4.4 Agent Orchestration Loop

The assistant agent enters a tool-using loop:

Analyze step
Build a prompt from:

system prompt,

recent conversation,

user message,

list of available tools (names + descriptions).

Ask LLM:

what is user trying to do?

which tool(s) should be called (if any)?

what arguments to use?

Tool execution step (via MCP client)

For each tool call decided by LLM:

validate against Tool Registry + RBACIQ.

call callTool(serverId, toolName, args).

store tool results in context.

Post-tool reasoning

Feed the tool results back to the LLM.

Ask it to:

decide if more tools are needed, or

produce final answer.

Termination

Stop when:

no more tools are needed, or

max step limit reached, or

a guardrail triggers an early exit.

Compose and return final message to the channel.

4.5 Logging & Telemetry

At the end of each run, the runtime records:

input text

assistant id

tools used (server, tool name, args shape, result shape)

duration, cost (tokens, etc.)

outcome (success/failure/error type)

This is stored in:

MLflow for experiment/prompt evaluation,

logging system for debugging/auditing,

metrics (Prometheus/Grafana/OTEL).

5. Platform Agent Runtime

The Platform Agent runs on the same runtime, but focuses on platform-level tasks.

5.1 Use Cases

Analyze tool usage:

suggest disabling unused tools,

suggest new assistants based on recurring patterns.

Analyze failures:

tools frequently failing for certain tenants,

propose configuration changes.

Assist with onboarding:

generate assistant manifests from simple tenant questionnaires.

Prompt optimization:

A/B testing prompts and recommending winning variants.

5.2 Tooling

Platform Agent uses tools such as:

registry.list_tools

registry.get_usage_metrics

prompt.get_version_history

rbac.list_roles

telemetry.query_runs

These are MCP tools exposed by SynteraIQ MCP Server and/or dedicated platform services behind the AI Gateway.

6. Error Handling & Guardrails

The runtime should:

6.1 Tool-Level Errors

Recover gracefully from:

tool timeouts,

invalid arguments,

permission errors.

Strategy:

provide the LLM with an error summary,

let it decide:

retry with different args,

ask the user to adjust input,

abort with a clear explanation.

6.2 Policy Violations

If a tool is disallowed for the tenant or user:

The MCP call is blocked by AI Gateway / RBACIQ.

The runtime:

logs the attempted call,

returns a safe message:

e.g. “You’re not allowed to perform this action.”

Assistant agents never bypass policy; they only see tools already filtered for them.

6.3 Safety & Data Guardrails

Guardrails may:

redact sensitive data from prompts/tool outputs,

deny certain categories of actions,

require human approval for high-risk workflows (CapEx above threshold, HR terminations, etc.).

The runtime integrates these via:

pre-processing of user input,

post-processing of tool results,

escalation hooks to human workflows.

7. Extensibility
7.1 Adding a New Assistant Agent

Define a new assistant manifest:

id, domain, description.

tools it can use.

prompt ids from Prompt Registry.

tenant/role constraints.

Add minimal handler code (if needed) or reuse generic assistant class.

Register manifest in platform storage.

Expose via UI / config to tenants.

No changes required to core runtime mechanics.

7.2 Adding New Tools

Implement MCP tool:

in SynteraIQ MCP Server, or

as a separate MCP connector.

Register tool in Tool Registry:

add description, schema, policies.

(Optional) Add tool-specific prompts to Prompt Registry.

Enable tool in assistant manifests.

Agents pick them up via registry-driven configuration; no core changes.

7.3 Introducing Prompt Registry

The runtime should already:

reference prompts by id (not inline text),

support a “prompt profile” per assistant.

Once the Prompt Registry is fully implemented, the runtime only needs:

an API client to fetch prompt text + metadata from the registry.

optional support for selecting prompt versions or doing staged rollout.

8. Implementation Notes (Suggested)

Language: Python, Go, or a mix (e.g., Python agents, Go gateway).

Patterns:

Use a pluggable Agent interface, e.g.:

interface Agent {
  handleTurn(ctx: TurnContext): Promise<AgentResponse>;
}


Implement PlatformAgent and AssistantAgent as Agents.

MCP Client: encapsulate it in a dedicated module/service so the rest of the code doesn’t depend on protocol details.

Testing:

Unit test agents with mocked MCP client.

Contract test tools and connectors separately.
