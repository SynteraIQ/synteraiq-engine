# End-to-End CapEx Autofill Integration Architecture

## Current State Analysis

### ✅ **WHAT WE HAVE**

#### 1. Document Processing (RAG)
- **Parsers**: CapEx-specific PDF/Word/Spreadsheet parsers
- **Chunkers**: Adaptive chunker for financial documents  
- **Vector Store**: Enhanced ChromaDB with persistence
- **Retriever**: CapEx-specific retriever with financial terms

#### 2. Orchestration Layer
- **PlanRunner**: Production async execution engine
- **StepExecutor**: Parallel execution with retries
- **Hooks & Caching**: Performance optimization
- **Observability**: Metrics collection

#### 3. Agents (Individual Components)
- **CostEstimatorAgent**: Extract costs from documents
- **ROIEstimatorAgent**: Calculate return on investment
- **DescriptionAgent**: Generate project descriptions
- **JustificationAgent**: Create business justifications
- **ProposalNumberAgent**: Generate unique IDs
- **AutofillAgent**: Combine outputs into form

#### 4. LLM Integration
- **Providers**: OpenAI & Claude clients
- **Prompts**: CapEx-specific prompt templates
- **Parser**: Response parsing & validation
- **Memory**: Context management

#### 5. Database Layer
- **Entities**: CapExProposal, AOPProject, WorkflowRun
- **Repositories**: Data access layer
- **Services**: Business logic layer

### ⚠️ **WHAT'S MISSING**

#### 1. RAG ↔ Orchestrator Connection
- No document ingestion pipeline
- Missing chunk → agent dispatch logic
- No vector store integration in orchestrator

#### 2. Agent ↔ RAG Integration  
- Agents don't query vector store for context
- No historical data retrieval
- Missing similarity search for proposals

#### 3. Persistence Flow
- Chunks not saved to vector DB after processing
- No structured data → DB persistence
- Missing knowledge base building

#### 4. End-to-End Pipeline
- No unified entry point
- Missing file upload → autofill flow
- No progress tracking across components

## Proposed E2E Architecture

```mermaid
graph TB
    subgraph "1. Document Upload"
        U[User Upload] --> FH[File Handler]
        FH --> VAL[Validation]
    end
    
    subgraph "2. Document Processing"
        VAL --> PAR[CapEx Parser]
        PAR --> CHK[Adaptive Chunker]
        CHK --> EMB[Embeddings]
    end
    
    subgraph "3. Orchestration"
        EMB --> ORCH[Orchestrator]
        ORCH --> PLAN[Plan Builder]
        PLAN --> RUN[PlanRunner]
    end
    
    subgraph "4. Agent Execution"
        RUN --> AG1[Cost Agent]
        RUN --> AG2[ROI Agent]
        RUN --> AG3[Description Agent]
        RUN --> AG4[Justification Agent]
        RUN --> AG5[Proposal# Agent]
    end
    
    subgraph "5. RAG Enhancement"
        AG1 --> RAG[Vector Store Query]
        AG2 --> RAG
        AG3 --> RAG
        RAG --> CTX[Context Retrieval]
        CTX --> LLM[LLM Processing]
    end
    
    subgraph "6. Persistence"
        LLM --> RES[Results]
        RES --> VDB[(Vector DB)]
        RES --> MDB[(Main DB)]
        RES --> FORM[Autofilled Form]
    end
```

## Implementation Plan

### Phase 1: Create Integration Service

```python
# rag/integration/capex_pipeline.py
class CapExRAGPipeline:
    """End-to-end pipeline for CapEx document processing"""
    
    def __init__(self):
        # Initialize components
        self.parser_factory = CapExParserFactory()
        self.chunker = AdaptiveChunker(config)
        self.vector_store = EnhancedChromaDBStore(config)
        self.retriever = CapExRetriever(self.vector_store)
        self.orchestrator = CapExOrchestrator()
        self.plan_runner = PlanRunner(executor_registry)
        
    async def process_document(self, file_path: str, metadata: Dict):
        """Main entry point for document processing"""
        
        # Step 1: Parse document
        parser = self.parser_factory.get_parser(file_path)
        blocks = await parser.parse(file_path)
        
        # Step 2: Chunk blocks
        chunks = self.chunker.chunk(blocks)
        
        # Step 3: Generate embeddings and store
        records = self._create_vector_records(chunks, metadata)
        self.vector_store.add(records)
        
        # Step 4: Build orchestration plan
        plan = self._build_processing_plan(chunks, metadata)
        
        # Step 5: Execute with agents
        context = await self.plan_runner.run(plan)
        
        # Step 6: Persist results
        await self._persist_results(context)
        
        return context.results
```

### Phase 2: Agent-RAG Integration

```python
# agents/common/rag_enhanced_agent.py
class RAGEnhancedAgent(BaseAgent):
    """Base agent with RAG capabilities"""
    
    def __init__(self, retriever: CapExRetriever):
        super().__init__()
        self.retriever = retriever
        
    async def process_with_context(self, request: AgentRequest):
        # Query similar documents
        query = CapExQuery(
            text=request.context,
            top_k=5,
            filters={"doc_type": "capex"}
        )
        similar_docs = self.retriever.retrieve_capex(query)
        
        # Enhance request with RAG context
        enhanced_request = self._enhance_with_rag(request, similar_docs)
        
        # Process with LLM
        return await self.process(enhanced_request)
```

### Phase 3: Executor Registry

```python
# orchestrator/executors/registry.py
class ExecutorRegistry:
    """Registry for all executor types"""
    
    def __init__(self, vector_store, llm_client):
        self.executors = {
            NodeKind.AGENT: AgentExecutor(vector_store),
            NodeKind.LLM: LLMExecutor(llm_client),
            NodeKind.RAG: RAGExecutor(vector_store),
            NodeKind.TOOL: ToolExecutor(),
        }
        
    def get_executor(self, kind: NodeKind):
        return self.executors.get(kind)
```

### Phase 4: Unified API Endpoint

```python
# api_gateway/routers/finance/capex_e2e.py
@router.post("/capex/autofill/e2e")
async def process_capex_document(
    file: UploadFile,
    metadata: Dict = {},
    db: AsyncSession = Depends(get_db)
):
    """End-to-end CapEx document processing"""
    
    # Initialize pipeline
    pipeline = CapExRAGPipeline()
    
    # Save uploaded file
    file_path = await save_upload(file)
    
    try:
        # Process document
        results = await pipeline.process_document(
            file_path=file_path,
            metadata={
                **metadata,
                "user_id": current_user.id,
                "account_id": current_user.account_id
            }
        )
        
        # Create response
        return {
            "success": True,
            "proposal_id": results.get("proposal_id"),
            "autofilled_fields": results.get("form_data"),
            "confidence_scores": results.get("confidence"),
            "processing_time": results.get("duration")
        }
        
    finally:
        # Cleanup temp file
        os.remove(file_path)
```

## Missing Component Implementations

### 1. Document → Chunk → Agent Dispatch

```python
class ChunkToAgentDispatcher:
    """Maps chunks to appropriate agents"""
    
    def dispatch(self, chunks: List[Chunk]) -> List[Step]:
        steps = []
        
        # Group chunks by content type
        financial_chunks = [c for c in chunks if c.metadata.is_financial]
        description_chunks = [c for c in chunks if "description" in c.text.lower()]
        
        # Create steps for each agent
        if financial_chunks:
            steps.append(Step(
                id="cost_extraction",
                kind=NodeKind.AGENT,
                params={
                    "agent": "cost_estimator",
                    "chunks": financial_chunks
                }
            ))
            
        # Continue for other agents...
        return steps
```

### 2. RAG Context Provider

```python
class RAGContextProvider:
    """Provides RAG context to agents"""
    
    async def get_context(self, query: str, doc_type: str) -> Dict:
        # Search vector store
        results = self.retriever.search_proposals(
            text=query,
            top_k=5
        )
        
        # Extract relevant context
        context = {
            "similar_proposals": [],
            "historical_costs": [],
            "approved_justifications": [],
        }
        
        for chunk in results:
            if "cost" in chunk.metadata.get("section", ""):
                context["historical_costs"].append(chunk.text)
            # Continue extraction...
            
        return context
```

### 3. Result Persistence Manager

```python
class ResultPersistenceManager:
    """Manages dual persistence to Vector DB and Main DB"""
    
    async def persist(self, results: Dict, chunks: List[Chunk]):
        # Save chunks to vector store for future RAG
        vector_records = self._chunks_to_records(chunks, results)
        self.vector_store.add(vector_records)
        
        # Save structured data to main DB
        proposal = CapExProposal(
            proposal_no=results["proposal_number"],
            description=results["description"],
            estimated_cost=results["estimated_cost"],
            roi_percentage=results["roi_analysis"]["percentage"],
            justification=results["justification"]
        )
        await self.proposal_service.create(proposal)
        
        # Update knowledge base
        await self._update_knowledge_base(results)
```

## Configuration Requirements

### 1. Environment Variables
```env
# Vector Store
CHROMA_PERSIST_DIR=/data/vector_store
CHROMA_COLLECTION=capex_documents

# LLM
OPENAI_API_KEY=xxx
ANTHROPIC_API_KEY=xxx
DEFAULT_LLM_PROVIDER=openai

# Orchestration
MAX_PARALLEL_AGENTS=5
AGENT_TIMEOUT_SECONDS=30
ENABLE_CACHING=true

# RAG
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
RETRIEVAL_TOP_K=10
SIMILARITY_THRESHOLD=0.7
```

### 2. Executor Configuration
```yaml
executors:
  agent:
    class: AgentExecutor
    config:
      timeout: 30
      retry_attempts: 3
      
  llm:
    class: LLMExecutor
    config:
      model: gpt-4
      temperature: 0.7
      max_tokens: 2000
      
  rag:
    class: RAGExecutor
    config:
      retrieval_k: 10
      rerank: true
```

## Testing Strategy

### 1. Unit Tests
```python
# tests/integration/test_e2e_pipeline.py
async def test_document_to_autofill():
    """Test complete document processing flow"""
    
    # Upload test document
    with open("tests/data/capex_proposal.pdf", "rb") as f:
        response = await client.post(
            "/capex/autofill/e2e",
            files={"file": f}
        )
    
    assert response.status_code == 200
    assert "proposal_id" in response.json()
    assert "autofilled_fields" in response.json()
```

### 2. Integration Tests
```python
async def test_rag_context_enhancement():
    """Test that agents use RAG context"""
    
    # Seed vector store with historical data
    await seed_vector_store()
    
    # Process new document
    results = await pipeline.process_document("new_proposal.pdf")
    
    # Verify context was used
    assert "similar_proposals" in results["metadata"]
    assert len(results["metadata"]["similar_proposals"]) > 0
```

## Performance Optimization

### 1. Parallel Processing
- Parse, chunk, and embed in parallel batches
- Execute independent agents concurrently
- Batch vector store operations

### 2. Caching Strategy
- Cache parsed documents (1 hour TTL)
- Cache embeddings (24 hour TTL)
- Cache LLM responses (configurable)
- Cache RAG queries (15 minute TTL)

### 3. Resource Management
- Limit concurrent file uploads
- Queue large documents
- Stream processing for huge files
- Cleanup temporary files

## Monitoring & Observability

### 1. Metrics to Track
```python
metrics = {
    "document_processing": {
        "parse_duration": timer,
        "chunk_count": counter,
        "embedding_duration": timer,
    },
    "orchestration": {
        "plan_execution_time": timer,
        "agent_success_rate": gauge,
        "cache_hit_rate": gauge,
    },
    "rag": {
        "query_latency": timer,
        "retrieval_accuracy": gauge,
        "context_relevance": gauge,
    },
    "persistence": {
        "vector_store_size": gauge,
        "db_write_latency": timer,
        "knowledge_base_growth": counter,
    }
}
```

### 2. Logging
```python
logger.info("e2e.pipeline.start", extra={
    "file_name": file.filename,
    "file_size": file.size,
    "user_id": user.id,
    "trace_id": trace_id
})
```

## Next Steps

### Immediate (MVP)
1. ✅ Create `CapExRAGPipeline` class
2. ✅ Wire up executor registry
3. ✅ Implement chunk → agent dispatcher
4. ✅ Add RAG context to agents
5. ✅ Create E2E API endpoint

### Short-term
1. Add progress tracking WebSocket
2. Implement batch document processing
3. Add result caching layer
4. Create admin monitoring dashboard

### Long-term
1. Multi-document analysis
2. Incremental learning from feedback
3. Custom agent training
4. Advanced workflow templates

## Conclusion

The E2E integration requires connecting existing components through:

1. **CapExRAGPipeline**: Central orchestrator
2. **ExecutorRegistry**: Unified executor management  
3. **RAGContextProvider**: Context enhancement
4. **ResultPersistenceManager**: Dual storage
5. **E2E API Endpoint**: Single entry point

With these additions, the system will support:
- Upload → Parse → Chunk → Embed → Store
- Query → Retrieve → Enhance → Process
- Execute → Persist → Learn → Improve

This creates a complete, production-ready CapEx autofill system.