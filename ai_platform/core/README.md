# Core AI Capabilities

**Purpose**: Foundational AI building blocks used by higher layers

## Consolidates
- ✅ `core_ai/` → Most modules move here
- ✅ `llm/parser/` → `parsing/`
- ✅ `llm/prompts/` → `prompts/`
- ❌ `core_ai/llm/` → Removed (gateway/ is better)

## Files to Add

**Embeddings**:
- [ ] `embeddings/base_embedding.py` - From core_ai/embedding/
- [ ] `embeddings/openai_embedding.py`
- [ ] `embeddings/bedrock_embedding.py`
- [ ] `embeddings/local_embedding.py` - From hugging_face/
- [ ] `embeddings/embedding_factory.py`

**Vector DB**:
- [ ] `vectordb/base_vectordb.py` - From core_ai/vectordb/
- [ ] `vectordb/pinecone_db.py`
- [ ] `vectordb/qdrant_db.py` - NEW
- [ ] `vectordb/vectordb_factory.py`

**Chunking**:
- [ ] `chunking/base_chunker.py` - From core_ai/chunker/
- [ ] `chunking/semantic_chunker.py`
- [ ] `chunking/sliding_chunker.py`
- [ ] `chunking/chunker_factory.py`

**Extraction**:
- [ ] `extraction/base_extractor.py` - From core_ai/extractor/
- [ ] `extraction/pdf_extractor.py`
- [ ] `extraction/docx_extractor.py`
- [ ] `extraction/metadata_extractor.py`

**Parsing**:
- [ ] `parsing/output_parser.py` - From llm/parser/base.py
- [ ] `parsing/json_parser.py` - From llm/parser/
- [ ] `parsing/format_parsers.py` - Consolidated

**Prompts**:
- [ ] `prompts/template_manager.py` - From llm/prompts/templates.py
- [ ] `prompts/prompt_chain.py` - From llm/prompts/chains.py
- [ ] `prompts/version_manager.py` - From llm/prompts/versioning.py
- [ ] `prompts/ab_test_manager.py` - From llm/prompts/optimization.py
- [ ] `prompts/finops/*` - From llm/prompts/finops/ (all files)

## Dependencies
- None (this is the foundation)

