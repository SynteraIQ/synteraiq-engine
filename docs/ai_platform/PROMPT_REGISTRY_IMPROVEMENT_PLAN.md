# Prompt Registry Improvement Plan

## Purpose
- Capture follow-up work for a dedicated prompt registry layer.
- Align stakeholders before implementation.
- Keep the LLM gateway domain-agnostic while improving prompt management.

## Current Context
- Gateway (`ai_platform.llm_gateway`) is intentionally neutral.
- CapEx prompts live in feature registries (`core_platform.services.finance.capex.llm.registry`).
- Keyword mapping and telemetry are ad hoc.
- Developers rely on manual intent-to-prompt mapping.
- No shared catalog describing ownership, status, or rollout readiness.

## Objectives
- Centralize prompt metadata (owners, domains, version, audit log).
- Support multi-playbook discovery with keyword tags.
- Standardize prompt lifecycle (draft → review → active → deprecated).
- Publish JSON schemas for input variables and structured output.
- Provide intent-keyword resolver utilities, keeping gateway clean.
- Future-proof for LiteLLM/MCP integrations without refactor.

## Scope & Non-Goals
- **In scope:** registry data model, storage layer, service contract, developer tooling, telemetry hooks.
- **Out of scope (future):** A/B testing UI, automated experimentation platform.

## Proposed Architecture
- **Registry Service:** Postgres-backed `PromptRegistryService` exposing CRUD, keywords, tagging.
- **Provider Interface:** `PromptDefinition` objects bundling template, variable schema, output schema, metadata.
- **Resolver Helpers:** Keyword matcher (synonyms + TF-IDF), deterministic mapping by playbook + intent, analytics events.
- **Versioning:** `version` string, `state` enum (`draft`, `review`, `active`, `deprecated`), append-only history table.
- **Authorization:** Reads allowed within playbook scope; mutations require platform admin; tools fetch by `prompt_id`.

## Data Model Sketch
| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID | Primary key |
| `prompt_id` | Text | Stable identifier |
| `playbook_id` | Text | Optional, null for global |
| `title` | Text | Human-friendly name |
| `description` | Text | Short summary |
| `template` | Text | Prompt template (Jinja-style variables) |
| `input_schema` | JSONB | JSON Schema for input |
| `output_schema` | JSONB | JSON Schema for output |
| `keywords` | Text[] | Free-form |
| `tags` | Text[] | e.g. `["capex", "budget"]` |
| `state` | Text | Draft/review/active/deprecated |
| `version` | Text | Semantic version |
| `owner_team` | Text | Jira/Slack routing |
| `created_by` | UUID | User reference |
| `updated_by` | UUID | User reference |
| `created_at` | Timestamptz | Audit |
| `updated_at` | Timestamptz | Audit |

## Workflow Guidelines
- Draft prompt in feature branch, register via migration/admin tool.
- Unit tests validate template variables against schema.
- Submit for review (peer + product).
- Promote to active; update agents/tools to reference new version.
- Record changelog; broadcast update.

## Migration Plan
1. Inventory existing prompt usage (CapEx, autofill, shared).
2. Map current prompt IDs to the target schema.
3. Seed registry via migration script.
4. Implement `PromptRegistryService` with caching.
5. Refactor tools/agents to fetch prompts by registry ID.
6. Add telemetry around prompt invocation success/failure.
7. Update docs + run a knowledge session.

## Dependencies & Open Questions
- Confirm datastore (Postgres vs. Dynamo).
- Decide feature flag rollout strategy.
- Align governance for prompt approvals.
- Plan multilingual handling (future requirement).
- Choose validation library (Pydantic vs. jsonschema).

## Next Steps
- Socialize this plan with stakeholders.
- Finalize schema + API contracts.
- Schedule implementation post current LLM refactor testing.
- Define acceptance tests (prompt retrieval + schema enforcement).
