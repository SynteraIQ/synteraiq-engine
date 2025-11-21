SynteraIQ AI Runtime Architecture
(Unified Agent · AI Gateway · MCP Servers/Connectors · Agents · Tools · Registries)

Overview

SynteraIQ is an enterprise agentic automation platform designed to unify internal systems and external SaaS tools behind one consistent abstraction: MCP tools.
This document outlines the core architecture, key components, and interaction flows of the SynteraIQ runtime.

Goals:

Unified API + MCP ingress (AI Gateway).

Single agent runtime with both platform agent and assistant agents.

Internal + external systems exposed as MCP tools.

Thin agents, fat tools/workflows.

Multi-tenant, RBAC-aware infrastructure.

Extensible via Prompt Registry and Tool/Capability Registry.

1. High-Level Architecture
Clients & Channels  ────────────────────────────────┐
                                                      │
  - SynteraIQ Web UI (REST/WebSocket)                 │
  - ChatGPT / Claude / LLMs (MCP)                     │
  - IDEs (VS Code / Cursor)                           │
                                                      ▼
                                            Unified Agent Runtime
                                       (Platform + Assistant Agents)
                                                      │
                                                      ▼
                                                MCP Client
                                                      │
                                                      ▼
                                               AI Gateway
                               (Unified Ingress for REST + MCP + Routing + RBACIQ)
                                                      │
                      ┌────────────────────────────────┼───────────────────────────────┐
                      ▼                                ▼                               ▼
             SynteraIQ MCP Server                External MCP Servers             REST/SaaS APIs
              (internal tools)                       (connectors)               (via MCP adapters)

2. Components
2.1 Unified Agent Runtime
Platform Agent

Provides system-level intelligence:

tool onboarding recommendations

telemetry analysis

assistant setup automation

prompt optimization suggestions

platform maintenance tasks

Assistant Agents

Domain-focused agents (e.g., CapEx, HR, IT, Finance).

interpret user intent

call MCP tools via MCP client

read prompts from Prompt Registry

follow tenant + RBAC policies from Tool Registry

Core Principles

Thin agents: no domain logic in the agent.

Fat tools: logic lives in tools/workflows.

Everything goes through MCP (internal + external).

2.2 AI Gateway (Unified API + MCP Layer)

SynteraIQ’s AI Gateway is the sole ingress for:

REST HTTP calls

MCP traffic (SSE + streamable HTTP)

IDE clients

External LLMs

Responsibilities
Ingress

REST endpoints (/api/*)

MCP connections (/.well-known/mcp*)

Routing

SynteraIQ MCP Server (internal domains)

External MCP servers (“connectors”)

REST → MCP adapters for non-MCP services

Policy Enforcement

tenant resolution

RBACIQ

rate limiting

per-assistant tool access

Observability

logs + traces (OTEL)

per-tool metrics

call audit trails (tenant, tool, user, latency)

2.3 SynteraIQ MCP Server (Internal Tools)

Exposes all internal capabilities as MCP tools.

Tool Namespaces

capex.*

hr.*

s3.*

it.*

meta.* (diagnostics, health, admin)

Responsibilities

direct DB access (Postgres)

S3/object storage operations

workflows via Temporal

domain aggregations

internal business logic

Optional: Northbound Connector

SynteraIQ MCP Server can be exposed to external clients (ChatGPT, IDEs) as a single MCP connector, enabling enterprise MPC workflows.

2.4 External MCP Servers / Connectors

All external systems are represented as connectors:

Jira MCP

Notion MCP

GitHub MCP

Slack MCP

Customer-hosted MCP servers

Internal enterprise REST services via MCP adapters

Registration

Registered via the Tool/Capability Registry:

server id

endpoint URL

auth scheme

tools exposed

per-tenant access policy

rate limits

metadata

Unified Agent calls them exactly the same as internal ones.

3. Registries & Shared Platform Services
3.1 Prompt Registry (Future Core Component)

Central store for all prompts:

system prompts for agents

tool invocation prompts

task-specific prompts

natural-language constraints

versioned template sets

Capabilities:

versioning + rollback

tagging (domain, assistant, env)

A/B rollout

assistant-specific prompt mapping

3.2 Tool / Capability Registry

Source of truth for all tools available to SynteraIQ.

Each capability entry includes:

id: capex.list_pending

namespace: capex

type: MCP / REST

backend:

MCP server id + tool name

optional REST path(s)

schema: input/output definitions

policies:

allowed tenants

RBAC roles required

quotas, rate limits

metadata:

description

owner team

version / status

3.3 RBACIQ & Tenant Service

tenant/org hierarchy

user/group structure

roles + scopes

“per-assistant per-tool” authorization

data access policies

integration with the AI Gateway

3.4 Temporal Workflows

Used for:

CapEx approvals

HR onboarding

multi-step enterprise processes

Workflows are exposed as MCP tools:

capex.start_workflow

capex.get_workflow_state

capex.approve_step

3.5 Observability & Telemetry

Using:

MLflow for experiment + prompt version tracking

OTEL for distributed tracing

Prometheus/Grafana compatible metrics

Tracked per:

agent

tool

tenant

connector

workflow

4. Runtime Flows
4.1 User Chat → Assistant Agent → Tools

User sends message via SynteraIQ UI or ChatGPT.

Unified Agent identifies intent + assistant.

Assistant loads relevant prompts + tools.

Uses MCP client → AI Gateway → internal/external tools.

Tools execute domain logic.

Response aggregated and returned to user.

4.2 External LLM → SynteraIQ as MCP Connector

External LLM configures SynteraIQ MCP as a tool server.

Calls tools like: capex.list_pending, hr.lookup_employee.

AI Gateway routes to SynteraIQ MCP Server.

Unified Agent or direct tool call executed.

Results returned to LLM.

4.3 Adding a New Connector

Register MCP server in Tool Registry.

Define tenant + role access.

Optionally add domain-specific prompts.

Assistant agents immediately gain access via policy.

4.4 Adding a New Assistant

Create assistant manifest:

enabled tools

prompts

tenant visibility

Register in platform.

No core code changes required.

5. Code Organization (Recommended)
synteraiq/
  architecture/
    ARCHITECTURE.md
    RUNTIME.md
    REGISTRY.md
  services/
    ai-gateway/
    unified-agent/
    mcp-server/
    rest-adapters/
    rbaciq/
    prompt-registry/
    tool-registry/
    telemetry/
  assistants/
    capex/
    hr/
    it/
  connectors/
    jira/
    notion/
    github/
    rest-adapter-templates/
  workflows/
    capex/
    hr/
  docs/
    examples/
    mcp/

6. Roadmap Integration

This architecture supports:

✔ Prompt Registry (v2)
✔ Assistant Templates
✔ Multi-tenant Tool Bundles
✔ Virtual MCP Servers
✔ Pipeline Integrations (MLflow)
✔ Enterprise audit + analytics
7. Summary

SynteraIQ’s architecture enables:

True unified access to internal + external systems.

Minimal agent business logic; heavy logic in MCP tools/workflows.

Scalable multi-tenant governance with RBACIQ.

Clear extension points for assistants, tools, connectors, and prompts.

Compatibility with external LLM runtimes (ChatGPT, Claude, IDEs).

This architecture is optimized for non-technical enterprises that need automation, workflow orchestration, and AI assistance across many systems.
