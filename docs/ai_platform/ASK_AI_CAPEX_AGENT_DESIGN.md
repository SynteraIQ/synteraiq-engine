# AskAI for CapEx — RAG + Agent Mode Integration Plan

## 1. Executive Summary
CapEx already stores proposal attachments in S3 and now passes normalized document payloads through the new `DocumentIngestionService` → `AutofillAgent`. The next goal is to make those same documents (and the structured autofill output) available to approvers and other CapEx actors via AskAI. We will piggyback on the existing knowledge stack — LLM gateway, Pinecone vector store, and RAG orchestration (`AskIQ`) — and extend it with a CapEx-specific ingestion/indexing flow and an agent profile that understands proposal workflow context.

This document summarizes the current RAG architecture, identifies the gaps for CapEx, and proposes an implementation plan to deliver “AskAI for CapEx” with agent-mode behaviour (tool usage + context-aware answers).

---

## 2. Current Knowledge & RAG Stack

### 2.1 Data Storage
- **Raw documents**: Proposal attachments are saved in S3 via `core_platform/services/finance/capex/proposal/attachment_service.py`. Paths follow the storage conventions defined in `core_platform/services/iq_framework/components/storage/s3_config.py`.
- **Knowledge ingestion (generic)**: Other playbooks push curated files into S3 and then run ingestion jobs that chunk, embed and index them. The ingestion toolchain lives under `core_platform/services/iq_framework` and `ai_platform/context`.

### 2.2 Embedding & Vector Store
- **Embedder**: `EmbedderFactory` (see `core_platform/services/iq_framework/components/embedding/embedder_factory.py`) instantiates OpenAI embeddings (default `text-embedding-3-small`, 1536 dims).
- **Vector DB**: `PineconeVectorService` manages vector namespaces and upserts (see `core_platform/services/vector`). `AskIQ.initialize_ask_iq_services()` eagerly caches Pinecone + embedder for latency.
- **Chunking**: The blueprint (`docs/ai_platform/3. ARCHITECTURE_BLUEPRINT.md`, `ai_platform/core/chunking`) describes a standard chunker that produces overlapping text windows with metadata references.

### 2.3 Retrieval & Generation
- **Retrieval**: `AskIQ` executes the RAG pipeline — `_retrieve_content` queries Pinecone with hybrid search, merges metadata filters, and returns scored chunks.
- **LLM Gateway**: Execution flows through the central LLM gateway (`llm/client`, provider-specific adapters). RAG answers are generated with `gpt-4` by default, streaming supported.
- **Knowledge APIs**: `/api/v1/knowledge/qa` and `/knowledge/search` expose AskIQ endpoints (currently work-in-progress TODOs in `api_gateway/routers/knowledge/search.py`).

### 2.4 Agent Mode
- The architecture blueprint defines “agents” (`ai_platform/agents`) that can decide between tools: RAG retrieval, workflow actions, autofill, etc. CapEx has not yet registered a dedicated agent profile, but the scaffolding exists (tool registry, context manager).

---

## 3. Gaps for CapEx AskAI
1. **Proposal attachments are not indexed**: Uploads stay in S3 and power autofill but are never chunked/embedded into Pinecone.
2. **Lack of CapEx knowledge namespace**: There is no dedicated `capex_proposals` (or similar) namespace with fine-grained RBAC metadata.
3. **Missing ingestion metadata**: We do not persist document IDs or chunk metadata that link vectors back to proposals, attachments, workflow runs, or owners.
4. **Agent configuration**: AskAI has no CapEx-specific agent profile that knows which knowledge base(s) to access, which tools to call (workflow status lookups, autofill summaries), or how to enforce approval-level RBAC.
5. **UI wiring**: Frontend has no AskAI interface in the CapEx playbook (e.g., Approvals page) and cannot surface citations pointing back to attachments.

---

## 4. Proposed Architecture for “AskAI for CapEx”

### 4.1 High-Level Flow
```
Upload / Autofill → DocumentIngestionService → S3 (raw + normalized)
                       ↓
                 Ingestion Job (async)
                       ↓
              Chunk + Embed (CapEx namespace)
                       ↓
          Pinecone (vectors) + Postgres (metadata)
                       ↓
          AskAI Agent (CapEx) ←→ Approver / User
```

### 4.2 Ingestion Pipeline
1. **Trigger**
   - When autofill starts (or proposal is saved), enqueue an ingestion job per uploaded file.
   - Job payload includes proposal ID, attachment ID, S3 key, normalized text from `DocumentIngestionService`, uploader, and visibility scope.

2. **Storage**
   - Continue storing the binary file in S3 (`proposal-attachments/<proposal-id>/<filename>`).
   - Write normalized text into S3 alongside (e.g., `.txt` or `.json` summarizing extraction) for reproducibility.

3. **Chunk + Embed**
   - Use existing chunker (target 800–1,000 token windows, 10–15% overlap, store chunk index, page numbers).
   - Embed with OpenAI (via `EmbedderFactory`), upsert into Pinecone namespace `capex_proposals`.

4. **Metadata Schema**
   - `document_id`: UUID referencing the `proposal_attachment` record.
   - `proposal_id`, `workflow_run_id` (if available), `playbook_slug`.
   - `visibility`: `["account:<id>", "workspace:<id>", "role:approver", ...]` encoded for RBAC scoping.
   - `source_type`: `capex_attachment`, `autofill_summary`, `approval_note` (future).
   - `file_name`, `mime_type`, `page_range`, `ingested_at`, `ingested_by`, checksum for dedupe.
   - `autofill_run_id`: links vector entries back to the structured extraction in case we need to rehydrate the autofill summary.

5. **Persistence**
   - Store per-chunk metadata in a new `capex_document_chunks` table (chunk id, offsets, vector id, visibility claims).
   - Record ingestion jobs in `capex_document_ingestions` (status, retries, last_error) for auditability.
   - Emit `capex.document.ingested` events so other services (notifications, analytics, anomaly detection) can subscribe.

### 4.3 Agent Orchestration Layer
- Define a CapEx-specific agent profile (`CapExAgentConfig`) under `ai_platform/agents/specialized/capex/`.
- Default tool chain: `AskIQ` (RAG), CapEx proposal/budget LangChain tools, `AutofillAgent` summariser, workflow status lookup (future).
- Context bootstrapping:
  - Proposal context: current proposal id, workflow run id, user roles, RBAC scopes.
  - Knowledge context: namespaces = [`capex_proposals`, `capex_policies`], dynamic filters (workspace, department).
- Decision policy: start with retrieval + summarisation, escalate to workflow tools when the user asks “approve/reject/hold” (temporal-first).

---

## 5. Existing CapEx LLM Assets (Current State)

### 5.1 Tool Registry (`llm/langchain/tool_registry.py`)
- Instantiates CapEx services (`AOPProjectService`, `AOPUploadService`, `CapExProposalService`) and exposes them via LangChain tools.
- Supports agent types: `general`, `proposals`, `approvals`, `aop` — all reuse the same `BudgetTools` and `ProposalTools` collections.
- Approval-related tools are partially disabled (the registry passes `approval_service=None`; workflow-aware replacements are pending).

### 5.2 BudgetTools (`llm/langchain/tools/budget_tools.py`)
- Implements project/department budget retrieval with OpenAI-friendly formatting.
- Key tools:
  - `get_project_budget`: summarises allocated/spent/remaining for a specific AOP project (uses `AOPProjectService.list_projects`).
  - `get_department_budget`: aggregates projects under a department.
  - `list_budget_summary`: produces Markdown tables for multiple departments/workspaces (see file for details).
- Handles currency conversions via `LocaleAwareFormatter` and defensive UUID parsing for workspace IDs.
- Returns rich Markdown strings ready for chat responses.

### 5.3 ProposalTools (`llm/langchain/tools/proposal_tools.py`)
- Suite of proposal-centric tools built on top of `CapExProposalService`:
  - `list_proposals`: grouped status view with currency breakdown, priority insights, table output.
  - `get_proposal_details`: deep dive into a single proposal (budget, workflow status, attachments, audit trail).
  - `get_proposal_context`: narrative summary for approvers (department, requester, AOP linkage).
  - `list_aop_projects`, `list_proposals_by_project`, `list_approvals` (currently limited because `ApprovalService` was removed).
- Many tools still assume synchronous access to enriched proposal DTOs; they will need refactoring once CQRS separation lands.

### 5.4 Prompt Templates (`llm/prompts/finops/capex_prompts.py`)
- Provides reusable prompt components:
  - `CapExTemplates.proposal_extraction()` used by the new `AutofillAgent` (structured field JSON schema).
  - `CapExProposalAnalyzer`, `CapExApprovalChain` templates for analysis/approval recommendations.
- These prompts are already imported by `llm/langchain/agent.py` to craft the base assistant persona (CapEx analyst tone).

### 5.5 Agent Shell (`llm/langchain/agent.py`)
- Defines the global assistant prompt emphasising CapEx expertise.
- Orchestrates tool selection via LangChain, but today it operates in a generic mode without proposal-specific context injection.
- Once the CapEx AskAI agent is introduced we can either extend this agent or migrate to the new `ai_platform/agents` runtime.

### 5.6 Gaps Observed in Current Stack
- Approval/workflow tools are stubbed out — need replacements that call `WorkflowQueryService` or the new orchestration endpoints.
- No integration with the new `DocumentIngestionService`; tool outputs cannot cite attachments yet.
- RBAC is coarse (`capex_proposals` capability). We must align with the proposal approval permissions before exposing sensitive data.

---

## 6. Implementation Plan (Draft)
1. **Ingestion MVP** (PR-A)
   - Persist normalized attachment text to S3.
   - Build ingestion worker to chunk + embed + push to Pinecone.
   - Create metadata tables and visibility policy.

2. **Agent Registration** (PR-B)
   - Add `CapExAgentConfig`, register available tools, wire AskIQ default namespace.
   - Implement context provider that resolves proposal/workflow from the frontend call.

3. **UI & API Wiring** (PR-C)
   - Expose `/api/v1/playbooks/capex/ask` endpoint that proxies to AskIQ/agent.
   - Frontend: add AskAI panel in Approvals + Proposals pages with citation display.
   - Surface attachment metadata (filename, page) in responses.

4. **Approval Tooling** (PR-D)
   - Replace legacy approval tool with calls to `WorkflowQueryService` + new workflow action endpoints.
   - Ensure agent can execute approve/reject/hold via generic workflow router (temporal-first).

5. **Observability & Guardrails** (PR-E)
   - Structured logging for ingestion + query.
   - Metrics: ingestion latency, retrieval hit rate, tool usage frequency.
   - Safety: enforce RBAC filters, redact sensitive numbers (supplier bank details) before returning.

---

## 7. Open Questions
- Do we need summarised embeddings (LLM-generated abstracts) in addition to raw chunks for better retrieval quality?
- How should we expire or reindex attachments when proposals are withdrawn or updated?
- What is the long-term story for multi-tenant isolation in Pinecone (per-account namespace vs filtered metadata)?
- Should ingest jobs run synchronously on submission for P0 docs, or can they lag slightly behind autofill?

---

## 8. Next Actions
1. Validate the ingestion design with the platform team (storage conventions, queueing strategy).
2. Inventory existing CapEx attachment metadata to estimate volume and Pinecone costs.
3. Draft `CapExAgentConfig` skeleton and review required tools with workflow engineers.
4. Define frontend UX for AskAI panel (placement, result layout, citation click-through).
