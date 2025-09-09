# IngestIQ Workflow Guide

This guide shows how to implement the complete IngestIQ workflow using the service layer.

## Overview

The IngestIQ workflow follows this pattern:
1. **Upload** → File stored in filesystem/S3
2. **Ingest** → Parse → Chunk → Embed → Index
3. **Ready** → Document is searchable

## Service Layer Usage

### 1. Using KnowledgeIQ Service (Recommended)

```python
from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ

# Create service instance
knowledge_iq = KnowledgeIQ(
    current_user_id=user_id,
    workspace_id=workspace_id
)

# Ingest document (handles complete pipeline)
result = await knowledge_iq.ingest_document(
    source_uri="/storage/knowledge/workspace_123/doc_456/document.pdf",
    content_type="application/pdf",
    metadata={
        "title": "SOP Document",
        "tags": ["AGL", "SOP"],
        "attributes": {
            "document_type": "SOP",
            "sop_no": "P&E/AGL/SOP/202"
        }
    }
)

if result.success:
    print(f"✅ Document ingested: {result.data['item_id']}")
    print(f"   Chunks created: {result.data['chunks_created']}")
else:
    print(f"❌ Failed: {result.message}")
```

### 2. Using Individual IQ Services

```python
from core_platform.services.iq_framework.core.ingest_iq import IngestIQ

# Create IngestIQ service
ingest_iq = IngestIQ(
    chunking_strategy="semantic",
    embedding_model="text-embedding-ada-002"
)

# Process document through pipeline
result = await ingest_iq.process(
    input_data=IngestInput(
        source_uri="/path/to/document.pdf",
        content_type="application/pdf",
        metadata={"title": "Document"}
    ),
    context=IQContext(
        user_id=user_id,
        workspace_id=workspace_id
    )
)
```

## API Endpoint Usage

### 1. Upload Document

```bash
curl -X POST "http://localhost:8000/api/v1/knowledge/documents/upload" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "data={\"title\":\"SOP Document\",\"tags\":[\"AGL\",\"SOP\"]}" \
  -F "file=@document.pdf"
```

**Response:**
```json
{
  "success": true,
  "data": {
    "doc_id": "12345678-1234-1234-1234-123456789012",
    "filename": "document.pdf",
    "file_url": "/storage/knowledge/workspace_123/doc_456/document.pdf",
    "status": "uploaded"
  },
  "message": "Document uploaded successfully"
}
```

### 2. Start Ingestion

```bash
curl -X POST "http://localhost:8000/api/v1/knowledge/documents/{doc_id}/ingest" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"force_reprocess": false}'
```

**Response:**
```json
{
  "doc_id": "12345678-1234-1234-1234-123456789012",
  "status": "processing",
  "workflow_id": "workflow_12345678-1234-1234-1234-123456789012",
  "message": "Document ingestion started successfully"
}
```

## Complete Workflow Example

```python
import asyncio
from uuid import UUID

async def complete_ingestion_workflow():
    """Complete IngestIQ workflow example."""
    
    # Step 1: Upload file (handled by API)
    print("1. 📁 File uploaded to storage")
    
    # Step 2: Create KnowledgeIQ service
    knowledge_iq = KnowledgeIQ(
        current_user_id=UUID("12345678-1234-1234-1234-123456789012"),
        workspace_id=UUID("87654321-4321-4321-4321-210987654321")
    )
    
    # Step 3: Ingest document (complete pipeline)
    print("2. 🔄 Starting IngestIQ pipeline...")
    
    result = await knowledge_iq.ingest_document(
        source_uri="/storage/knowledge/workspace_123/doc_456/document.pdf",
        content_type="application/pdf",
        metadata={
            "title": "Stop Bar Lighting Procedures",
            "tags": ["AGL", "Lighting", "Procedures"],
            "attributes": {
                "document_type": "SOP",
                "sop_no": "P&E/AGL/SOP/202",
                "domain": "AGL"
            }
        }
    )
    
    if result.success:
        print("✅ IngestIQ pipeline completed!")
        print(f"   - Document ID: {result.data['item_id']}")
        print(f"   - Chunks created: {result.data['chunks_created']}")
        print(f"   - Processing time: {result.data['processing_time_ms']}ms")
        
        # Step 4: Document is now searchable
        print("3. 🔍 Document is now searchable!")
        
        # Test search
        search_result = await knowledge_iq.search_content(
            query="lighting procedures",
            filters={"document_type": "SOP"},
            limit=5
        )
        
        if search_result.success:
            print(f"   - Search results: {len(search_result.data['results'])}")
        
    else:
        print(f"❌ Pipeline failed: {result.message}")

# Run the workflow
asyncio.run(complete_ingestion_workflow())
```

## Pipeline Steps

### 1. Parse Content
- Uses `ParserFactory` to create appropriate parser (PDF, Word, Text)
- Extracts text, pages, sections, and metadata
- Handles different file formats automatically

### 2. Chunk Content
- Uses `ChunkerFactory` to create chunker (semantic, layout-aware)
- Splits text into searchable chunks
- Preserves document structure and context

### 3. Generate Embeddings
- Uses `EmbedderFactory` to create embedder (OpenAI, Local)
- Generates vector embeddings for each chunk
- Supports batch processing for efficiency

### 4. Update Search Index
- Uses `IndexerFactory` to create indexer (Vector, BM25, Hybrid)
- Stores embeddings in pgvector
- Updates search indexes for retrieval

## Configuration

### IngestIQ Configuration
```python
ingest_iq = IngestIQ(
    chunking_strategy="semantic",  # or "layout"
    embedding_model="text-embedding-ada-002"  # or "all-MiniLM-L6-v2"
)
```

### Storage Configuration
```python
storage = StorageFactory.create_storage("filesystem", {
    "base_path": "./public",
    "max_file_size": 50 * 1024 * 1024,  # 50MB
    "allowed_extensions": [".pdf", ".docx", ".txt", ".md"]
})
```

## Error Handling

The service layer provides comprehensive error handling:

```python
try:
    result = await knowledge_iq.ingest_document(...)
    
    if result.success:
        # Handle success
        process_result(result.data)
    else:
        # Handle service error
        handle_error(result.message)
        
except Exception as e:
    # Handle unexpected error
    handle_exception(e)
```

## Monitoring and Logging

All IQ services include built-in monitoring:

- **Processing time tracking**
- **Error logging with context**
- **Performance metrics**
- **Audit trails**

## Next Steps

1. **Add Temporal Workflows** for long-running processes
2. **Implement S3 Storage** for cloud deployment
3. **Add Progress Tracking** for UI updates
4. **Create Batch Processing** for multiple documents
5. **Add Retry Logic** for failed operations

## Integration with Other IQ Services

```python
# After ingestion, use other IQ services
knowledge_iq = KnowledgeIQ()

# Search
search_result = await knowledge_iq.search_content("query")

# Ask questions
answer_result = await knowledge_iq.ask_question("What are the procedures?")

# Publish content
publish_result = await knowledge_iq.publish_content(content_id)
```

This completes the IngestIQ workflow implementation using the service layer! 🚀
