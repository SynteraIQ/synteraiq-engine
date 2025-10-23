# Context Layer

**Purpose**: Unified context management for all AI operations

## Consolidates
- ✅ `llm/memory/` → `memory/`
- ✅ `core_platform/services/redis/llm_context_service.py` → `managers/conversation_manager.py`
- ❌ `core_ai/context_manager/` (in-memory) → Removed

## Files to Add

**Managers**:
- [ ] `managers/conversation_manager.py` - Redis-backed conversation history
- [ ] `managers/page_context_manager.py` - Extract page context
- [ ] `managers/user_context_manager.py` - User/workspace context
- [ ] `managers/rag_context_manager.py` - RAG retrieval context

**Memory**:
- [ ] `memory/redis_memory.py` - From llm/memory (Redis backend)
- [ ] `memory/vector_memory.py` - Semantic memory
- [ ] `memory/memory_store.py` - Storage abstraction

**RAG**:
- [ ] `rag/retrieval_engine.py` - Hybrid search engine
- [ ] `rag/hybrid_search.py` - Vector + keyword
- [ ] `rag/reranker.py` - Rerank results
- [ ] `rag/citation_builder.py` - Build citations

**Knowledge**:
- [ ] `knowledge/knowledge_graph.py` - Entity relationships
- [ ] `knowledge/kb_manager.py` - Multi-KB support
- [ ] `knowledge/access_control.py` - KB permissions

## Dependencies
- ai_platform.core (embeddings, vectordb)
- core_platform.services.redis

