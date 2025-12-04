# Core AI Capabilities

**Purpose**: Foundational AI building blocks used by higher layers

## Consolidates
- ✅ `core_ai/` → Moved here (embeddings, vectors, chunking, extraction)
- ✅ `llm/parser/` → `parsing/`
- ✅ `llm/prompts/` → `prompts/`
- ❌ `core_ai/llm/` → Removed (gateway/ is better)

## Status

**Embeddings**:
- [x] `embeddings/base_embedding.py`
- [x] `embeddings/openai_embedding.py`
- [x] `embeddings/bedrock_embedding.py`
- [x] `embeddings/local_embedding.py` (sentence transformers)
- [x] `embeddings/embedding_factory.py`

**Vector DB**:
- [x] `vectordb/base_vectordb.py`
- [x] `vectordb/pinecone_db.py`
- [ ] `vectordb/qdrant_db.py` - TODO
- [x] `vectordb/vectordb_factory.py`

**Chunking**:
- [x] `chunking/base_chunker.py`
- [x] `chunking/semantic_chunker.py`
- [x] `chunking/sliding_chunker.py`
- [x] `chunking/chunker_factory.py`

**Extraction**:
- [x] `extraction/base_extractor.py`
- [x] `extraction/pdf_extractor.py`
- [x] `extraction/docx_extractor.py`
- [x] `extraction/metadata_extractor.py`

**Parsing**:
- [ ] `parsing/output_parser.py`
- [ ] `parsing/json_parser.py`
- [ ] `parsing/format_parsers.py`

**Prompts**:
- [ ] `prompts/template_manager.py`
- [ ] `prompts/prompt_chain.py`
- [ ] `prompts/version_manager.py`
- [ ] `prompts/ab_test_manager.py`
- [ ] `prompts/finops/*` - From llm/prompts/finops/

## Dependencies
- None (this is the foundation)
