## CapEx Autofill Migration Plan

### 1. Current Code Structure (As-Is)

| Layer | File(s) | Responsibility Today |
|-------|---------|----------------------|
| HTTP | `api_gateway/routers/finance/capex/autofill.py` | Validates FastAPI request, decodes uploads, base64-encodes binaries, instantiates `CapExAutofillService`, returns mapper output. |
| Contracts | `api_gateway/contracts/v1/finance/capex/autofill.py` | Request/response Pydantic models (legacy shape). |
| Validator | `api_gateway/validators/finance/capex/autofill.py` | Ensures request payload matches contract. |
| Service | `core_platform/services/finance/capex/proposal/autofill_service.py` | Lazily creates `llm` clients, performs prompt formatting, JSON parsing, confidence scoring, suggestion logic in one class. |
| LLM Layer | `llm/` package (`client.py`, `enhanced_client.py`, prompts) | Legacy orchestration over `core_ai` primitives. |
| Core AI | `core_ai/extractor/pdf_extractor/`, `core_ai/prompt_manager/`, `core_ai/embedding/` | Provides PDF text extraction, prompt templates, embeddings (currently bypassed by CapEx autofill). |

**Execution Flow**
1. FastAPI endpoint receives files + form data, validates limits, base64-encodes any non-text assets.
2. Router instantiates `CapExAutofillService` (no DI) and calls `autofill_with_confidence`.
3. Service loops through documents → `_extract_with_context` → LLM call or mock fallback.
4. Response JSON is cleaned via regex-heavy logic, mapped to flattened fields, confidence heuristics applied, suggestions generated.
5. Router mapper emits legacy contract shape.

**Current Limitations**
- Document ingestion ignores shared extractor utilities; PDFs become base64 noise for the LLM.
- Service is god-object: transport, orchestration, domain logic, and infrastructure concerns intermixed.
- No tracing/metrics/rate limiting; failures fall back to canned data, hiding real errors.

### 2. Cleanup & Refactor Requirements

#### Immediate Cleanup Items
- Adopt shared `core_ai` extractors (`PdfExtractor`, `document_converter`) for all uploads.
- Extract document normalization into a dedicated helper/service (`DocumentIngestionService`).
- Separate confidence scoring, suggestion generation, and field mapping into dedicated components or mixins.
- Replace `_mock_extraction` with explicit domain error handling; surface failures to callers.
- Remove regex-based JSON repairs once extraction runs through structured tooling.
- Add structured logging (no raw document dumps) with correlation IDs.

#### Architectural Refactor Tasks
1. **Ports & Adapters**: Define `CapExAutofillPort` (ABC) returning a typed `AutofillResult`; implement adapter leveraging `ai_platform` agent/tool.
2. **Dependency Injection**: Ensure router obtains adapter via DI (no direct instantiation). Services receive dependencies through constructors or providers.
3. **Observability**: Integrate tracing, metrics, and rate limiting using `ai_platform/observability` decorators and middleware.
4. **Contracts Alignment**: Introduce DTOs (`AutofillFieldResult`, `AutofillMetadata`) and update contracts/mappers with versioning strategy if UI needs gradual rollout.
5. **Error Surface**: Distinguish between extraction failure, unsupported format, permission issues; propagate codes/enums rather than silent fallbacks.

### 3. Key Gaps Summary
1. **Document ingestion**: No PDF parsing, no chunking, no multi-document aggregation.
2. **Architecture alignment**: Domain depends on legacy `llm`; router holds business logic; no clean ports.
3. **Domain validation**: Heuristic field mapping, missing currency normalization, mock fallback obscures issues.
4. **Observability**: No metrics/tracing, limited logging, no rate limiting or audit trail for AI usage.

### 4. Target Role of `core_ai`
- **Short term**: Continue providing extractors, prompt templates, embeddings. Access through adapters only.
- **Medium term**: Migrate required pieces into `ai_platform/core` modules to standardize tooling.
- **Rule**: Domain modules (`core_platform/services/...`) depend only on `ai_platform` ports, never directly on `core_ai` or `llm`.

### 5. Migration Strategy (PR Breakdown)
| PR | Scope | Notes |
|----|-------|-------|
| **PR‑0** | *(Optional)* Baseline tests | Reintroduce async tests capturing current behaviour (single/multi-file, target field, fallback) for regression safety. |
| **PR‑1** | Shared document ingestion | Build `DocumentIngestionService` using `core_ai` extractors; stop sending base64 to LLM; attach metadata (page count, mime). |
| **PR‑2** | Agent/tool scaffolding | Create `ai_platform/agents/common/autofill_agent.py` and `ai_platform/core/tools/autofill_tool.py`; migrate LLM interaction; register with `ToolRegistry`. |
| **PR‑3** | Ports & façade | Define `CapExAutofillPort`, adapter, and refactor `CapExAutofillService` into a thin façade. |
| **PR‑4** | Router thinning | Inject adapter via DI; remove orchestration logic from FastAPI router; unify error handling. |
| **PR‑5** | Contracts/mappers | Align response payload with new DTOs (confidence enums, document provenance). Introduce contract versioning if required for UI. |
| **PR‑6** | Observability & policy | Add tracing, metrics, structured logging, and AI usage auditing/rate limiting via `ai_platform/observability`. |
| **PR‑7** | Legacy cleanup | Remove direct `llm` imports, delete obsolete helpers (`_mock_extraction`, regex repair), update docs. |
| **PR‑8+** | Enhancements | Explore RAG pipeline, Temporal orchestration, advanced validations (currency conversion, AOP cross-check), UI improvements. |

### 6. Immediate Next Steps
1. Document ingestion service now lives in `ai_platform/core/document_ingestion`; ensure DI via providers (e.g. ServiceHandler) before rolling to other routers.
2. Verify CapEx autofill end-to-end with the new ingestion port (focus on PDF edge cases like `ADP_AVP_Violations Processes_Aerosimple.pdf`).
3. Expose AutofillAgent via a tool entry point and register it (ToolRegistry) before wiring CapEx adapter (PR‑3).
4. Keep all changes confined to `synteraiq-engine`; avoid touching `synteraiq-ui` during backend refactor.
5. Curate a CapEx field catalogue in `core_platform/services/finance/capex/autofill_fields.yaml`; drive structured vs. narrative extraction, confidence thresholds, and UI mapping from this config.

### 7. Recommended Python Design Patterns
- **Ports & Adapters (Hexagonal)**: ABC for `CapExAutofillPort` and adapter implementing it; keeps domain independent of infrastructure.
- **Dependency Injection**: Constructor injection or provider functions for agents, extractors, repositories; avoid singletons.
- **Lazy Providers**: Use lazy properties for expensive clients (LLM, embeddings) behind interfaces to control lifecycle.
- **Mixins**: Encapsulate cross-cutting logic (confidence scoring, currency normalization) in mixins reused by multiple services.
- **Strategy Pattern**: Allow multiple extraction strategies (LLM-only, RAG-backed, template-based) behind a common interface.
- **Template Method**: Base class for document ingestion workflow (validate → convert → extract → chunk).
- **Pydantic Models**: Strongly typed DTOs for input/output to enforce contract and ease validation.
- **Enum Helpers**: Define enums with utility methods (e.g., `ConfidenceLevel.is_high()`) instead of string comparisons.
- **Async Context Managers**: Wrap external calls for tracing/metrics and ensure cleanup.
- **Observability Decorators**: Apply cross-cutting instrumentation without scattering logging code.

### 8. Cleanup Checklist (Detailed)
- [ ] Remove base64 fallback once extractors integrated.
- [ ] Delete `_mock_extraction` and `_fallback_extraction`; replace with explicit error propagation.
- [ ] Extract regex JSON cleaning into dedicated parser or eliminate by relying on structured output.
- [ ] Centralize confidence thresholds in configuration (no magic numbers inline).
- [ ] Document new flow in `docs/ai_platform` and CapEx feature docs; update onboarding guides.
- [ ] Coordinate contract changes with frontend; supply migration notes and testing strategy.

### 9. Open Questions
- Preferred vector store/chunking strategy for future RAG integration (`core_ai/vectordb`, `ai_platform/core/chunking`)?
- Should tenant-specific prompt/version management be included early or deferred?
- Keep autofill synchronous or offload to Temporal workflow once agent exists?
- How do we expose provenance (document name, page, extractor) to UI without leaking sensitive data?

This plan is the canonical reference for the autofill migration in `synteraiq-engine/docs/ai_platform/`. Update it as milestones complete.
