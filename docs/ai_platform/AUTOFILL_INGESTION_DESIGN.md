# Autofill Ingestion & Agent Design

## 1. Purpose & Goals
- **Make Autofill a reusable capability** across playbooks by moving document handling and LLM orchestration into `ai_platform`.
- **Thin the HTTP layer**: routers should only validate requests and delegate to services via ports.
- **Standardize document normalization** (PDF, DOCX, text, base64 fallback) so other features (workflows, RAG ingestion, AI agents) can reuse it.
- **Enable clean architecture**: domain services depend on ports/adapters, not raw utilities.
- **Improve observability** (tracing, metrics, rate limiting) around AI-powered operations.

## 2. Proposed Architecture
```
FastAPI Router (CapEx Autofill)
  ↓ (dependency-injected port)
DocumentIngestionPort (ai_platform)
  ↓
DocumentIngestionService (Strategy Registry)
  ├── PdfExtractionStrategy
  ├── DocxExtractionStrategy
  └── TextExtractionStrategy
  ↓
Normalized DocumentPayload[]
  ↓
AutofillAgentPort (ai_platform)
  ↓
AutofillAgent + AutofillTool (ingestion + LLM + post-processing)
  ↓
AutofillResult (service model)
  ↓
CapEx Domain Adapter (CapExAutofillService facade)
```
- **ai_platform/core/document_ingestion** hosts strategies and service (provider-agnostic logic).
- **ai_platform/autofill** owns agent/tool, DTOs, confidence scoring mixins.
- **core_platform/services** provide thin adapters that call ports and map results to domain responses.

## 3. Modules & Responsibilities

### ai_platform/core/document_ingestion
- `ingestion_port.py`: defines `DocumentIngestionPort` interface with `normalize(files, additional_context)`.
- `service.py`: orchestrates strategy selection, builds `DocumentPayload` list.
- `strategies/`: concrete implementations (PDF, DOCX, Text, fallback).
- `models.py`: `DocumentPayload`, `DocumentMetadata`, enums for `DocumentType`, `ExtractionMethod`.

### ai_platform/autofill
- `ports.py`: `AutofillAgentPort`, `AutofillRequest`, `AutofillResult`, `AutofillFieldResult`.
- `agent.py`: orchestrates ingestion port + LLM prompt + post-processing (confidence, suggestions).
- `tool.py`: registers agent with ToolRegistry for reuse by workflows, chat, etc.
- `mixins.py`: shared confidence scoring / formatting logic.

### core_platform/services/finance/capex
- `CapExAutofillService` becomes a façade over `AutofillAgentPort`.
- Router obtains ingestion + agent via DI (ServiceHandler) instead of manual instantiation.
- Domain-specific mapping (proposal DTO, business rules) stays here.

## 4. Contracts & DTOs

### Document Ingestion
```python
class DocumentPayload(BaseModel):
    id: str
    filename: str
    content_type: str
    raw_text: str
    extraction_method: ExtractionMethod
    document_type: DocumentType
    metadata: DocumentMetadata
```
- `DocumentMetadata` includes size, page count, strategy used, confidence of detection.

### Autofill Agent
```python
class AutofillRequest(BaseModel):
    documents: List[DocumentPayload]
    context: Dict[str, Any]
    target_fields: Optional[List[str]] = None

class AutofillFieldResult(BaseModel):
    field: str
    value: Any
    confidence: float
    confidence_level: ConfidenceLevel
    source_document: str
    requires_review: bool

class AutofillResult(BaseModel)  # service model mapped to HTTP contract via mapper:
    fields: List[AutofillFieldResult]
    metadata: AutofillMetadata
    suggestions: List[AutofillSuggestion]
```
- `AutofillMetadata` tracks overall confidence, docs processed, ingestion methods.

## 5. Design Patterns
- **Strategy**: document extraction strategies (PDF, DOCX, Text) registered with the ingestion service.
- **Template Method**: base class for extraction workflow (`prepare → extract → post_process`).
- **Ports & Adapters**: `DocumentIngestionPort`, `AutofillAgentPort` decouple domain from infrastructure.
- **Dependency Injection**: routers/services receive ports from DI container (`ServiceHandler`).
- **Mixins**: confidence scoring, formatting utilities shared between agent and domain mappers.
- **Factory**: optional strategy factory for selecting the appropriate extractor.
- **Observability Decorators** (future PR): wrap ingestion/agent operations for tracing/metrics.

## 6. Migration Plan Alignment
| Step | Scope | Notes |
|------|-------|-------|
| PR‑1 | Move ingestion logic into `DocumentIngestionService`; routers call the port | Current task. Router becomes thin; service consumes normalized payloads. |
| PR‑2 | Implement `AutofillAgent` + tool using the port | CapEx service delegates to agent; returns `AutofillResult` service model. |
| PR‑3 | Introduce adapters in `core_platform` | `CapExAutofillService` becomes façade; router uses DI. |
| PR‑4 | Align contracts/mappers | Router/domain map agent DTOs to existing API contract (with versioning if needed). |
| PR‑5 | Observability | Add tracing, metrics via `ai_platform/observability`. |
| PR‑6 | Cleanup & reuse | Remove legacy extraction code; document reuse across playbooks. |

## 7. Open Questions / Risks
- **OCR support**: do we need to plug in Tesseract or Bedrock OCR for scanned PDFs? (Out of scope for initial move; flag for follow-up.)
- **Caching**: PdfExtractor instantiation per request; evaluate caching/pooling once load tested.
- **Tenant overrides**: allow customer-specific extraction configs? (Add to agent config later.)
- **Error propagation**: decide whether ingestion failures should abort or return partial results with diagnostics.
- **Frontend alignment**: ensure UI can consume enhanced metadata (extraction method, doc type) when exposed.

## 8. Testing Strategy
- Unit tests per extraction strategy (PDF happy/edge cases, DOCX fallback, base64 fallback).
- Integration tests for `DocumentIngestionService` ensuring consistent `DocumentPayload` output.
- Agent-level tests: mock LLM client, verify confidence scoring & suggestions remain consistent.
- End-to-end smoke test from router → agent using sample PDF/DOCX files (including the prospect’s problematic PDF).

## 9. Next Actions
1. Expose `DocumentIngestionService` via shared DI providers where needed (optional hardening).
2. Register `AutofillAgent` as a tool (ToolRegistry) and build the CapEx adapter facade (PR‑3).
3. Update migration plan and docs as subsequent PRs close.
