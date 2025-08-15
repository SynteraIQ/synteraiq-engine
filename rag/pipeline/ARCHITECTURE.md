# RAG Pipeline Architecture

## Design Philosophy

The RAG pipeline system follows a **layered architecture** with clear separation of concerns:

```
┌─────────────────────────────────────┐
│     Domain-Specific Pipelines       │  ← CapEx, HR, Legal, etc.
├─────────────────────────────────────┤
│      Autofill Pipeline Base         │  ← Form autofilling logic
├─────────────────────────────────────┤
│        Base RAG Pipeline            │  ← Core RAG operations
├─────────────────────────────────────┤
│    Components (Parser/Chunker/...)  │  ← Reusable components
└─────────────────────────────────────┘
```

## Core Components

### 1. Base RAG Pipeline (`base_pipeline.py`)
**Purpose**: Foundation for ALL document processing

**Responsibilities**:
- Document parsing
- Text chunking  
- Embedding generation
- Vector storage
- Retrieval operations

**NOT Responsible For**:
- Business logic
- Form-specific knowledge
- Agent orchestration

```python
# Generic document ingestion
pipeline = GenericRAGPipeline(parser, chunker, store, retriever)
result = await pipeline.ingest_document("document.pdf")
```

### 2. Autofill Pipeline (`autofill_pipeline.py`)
**Purpose**: Orchestrates document → form autofilling

**Responsibilities**:
- Field extraction coordination
- Agent orchestration
- RAG context enhancement
- Source attribution

**NOT Responsible For**:
- Specific form fields
- Domain business rules
- Field validation logic

```python
# Form-agnostic autofilling
pipeline = AutofillPipeline(plan_runner, extractors)
result = await pipeline.process(file_path, form_type="generic")
```

### 3. Domain Pipelines (`finance/capex_autofill_pipeline.py`)
**Purpose**: Domain-specific implementations

**CapEx Pipeline Responsibilities**:
- CapEx field definitions
- Financial calculations
- CapEx validation rules
- Proposal number generation

```python
# CapEx-specific autofilling
pipeline = CapExAutofillPipeline(...)
result = await pipeline.process_capex_document("proposal.pdf")
```

## Why This Architecture?

### 1. **Separation of Concerns**
- **RAG Logic**: Isolated in base pipeline
- **Orchestration**: Handled by autofill pipeline
- **Business Logic**: In domain pipelines

### 2. **Reusability**
```python
# Same base for different domains
class HRAutofillPipeline(AutofillPipeline):
    def _build_extraction_plan(self, chunks, form_type="hr"):
        # HR-specific logic
        
class LegalAutofillPipeline(AutofillPipeline):
    def _build_extraction_plan(self, chunks, form_type="legal"):
        # Legal-specific logic
```

### 3. **Extensibility**
New form types just extend `AutofillPipeline`:
- Override `_build_extraction_plan()`
- Define domain fields
- Add validation rules

### 4. **Clear Naming**
- `base_pipeline.py` → Generic RAG operations
- `autofill_pipeline.py` → Form autofilling orchestration
- `capex_autofill_pipeline.py` → CapEx-specific autofilling

## Component Interactions

```mermaid
graph TD
    subgraph "User Request"
        U[Upload CapEx Document]
    end
    
    subgraph "CapEx Pipeline"
        CP[CapExAutofillPipeline]
        CP --> FD[CapEx Fields]
        CP --> CV[CapEx Validation]
    end
    
    subgraph "Autofill Base"
        AP[AutofillPipeline]
        AP --> OR[Orchestration]
        AP --> FE[Field Extraction]
    end
    
    subgraph "RAG Base"
        RP[BaseRAGPipeline]
        RP --> PA[Parse]
        RP --> CH[Chunk]
        RP --> EM[Embed]
        RP --> ST[Store]
    end
    
    U --> CP
    CP --> AP
    AP --> RP
```

## Usage Examples

### 1. Generic Document Ingestion
```python
# Just store documents for search
from rag.pipeline.base_pipeline import GenericRAGPipeline

pipeline = GenericRAGPipeline(parser, chunker, store, retriever)
await pipeline.ingest_document("research_paper.pdf")
```

### 2. CapEx Form Autofilling
```python
# Autofill CapEx form
from rag.pipeline.finance.capex_autofill_pipeline import CapExAutofillPipeline

pipeline = CapExAutofillPipeline(runner, extractors, parser, chunker, store, retriever)
result = await pipeline.process_capex_document("proposal.pdf")
form_data = result.form_data  # {"proposal_number": "...", "cost": 50000, ...}
```

### 3. HR Form Autofilling
```python
# Autofill HR form (future)
from rag.pipeline.hr.hr_autofill_pipeline import HRAutofillPipeline

pipeline = HRAutofillPipeline(runner, extractors, parser, chunker, store, retriever)
result = await pipeline.process_hr_document("resume.pdf")
form_data = result.form_data  # {"name": "...", "experience": 5, ...}
```

## File Organization

```
rag/
├── pipeline/                    # All pipeline implementations
│   ├── __init__.py
│   ├── base_pipeline.py        # Core RAG operations
│   ├── autofill_pipeline.py    # Form autofilling base
│   ├── ARCHITECTURE.md         # This file
│   │
│   ├── finance/                # Financial domain pipelines
│   │   ├── __init__.py
│   │   ├── capex_autofill_pipeline.py
│   │   └── budget_autofill_pipeline.py
│   │
│   ├── hr/                     # HR domain pipelines
│   │   ├── __init__.py
│   │   ├── recruitment_pipeline.py
│   │   └── onboarding_pipeline.py
│   │
│   └── legal/                  # Legal domain pipelines
│       ├── __init__.py
│       └── contract_review_pipeline.py
│
├── ingestion/                   # Parsing and chunking
├── vectorstore/                 # Vector storage
├── retrieval/                   # Search and retrieval
└── integration/                 # Legacy integration code
```

## Key Benefits

1. **Modularity**: Each layer has a single responsibility
2. **Testability**: Can test RAG, autofill, and domain logic separately
3. **Maintainability**: Changes to CapEx logic don't affect HR pipeline
4. **Scalability**: Easy to add new form types
5. **Clarity**: Clear naming shows exactly what each component does

## Migration Path

From old structure:
```python
# Old: Everything mixed in one file
from rag.integration.capex_pipeline import CapExRAGPipeline
```

To new structure:
```python
# New: Clear separation
from rag.pipeline.finance.capex_autofill_pipeline import CapExAutofillPipeline
```

## Future Extensions

1. **More Domain Pipelines**:
   - `ProcurementAutofillPipeline`
   - `InvoiceProcessingPipeline`
   - `ContractAnalysisPipeline`

2. **Enhanced Base Features**:
   - Multi-document processing
   - Incremental updates
   - Version control

3. **Advanced Autofill**:
   - ML-based field detection
   - Confidence thresholds
   - User feedback learning