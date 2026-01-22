# RAG Adapter Setup Guide

## Overview

The RAG (Retrieval-Augmented Generation) adapter uses your existing infrastructure:
- **Pinecone** vector database
- **OpenAI embeddings** (text-embedding-3-small)
- **Semantic chunking**

This replaces Gemini File Search with your own RAG system, providing:
- ✅ No rate limits (you control them)
- ✅ Better search quality (hybrid search available)
- ✅ Cost control
- ✅ Full customization

## Prerequisites

1. **Pinecone API Key**: Set `PINECONE_API_KEY` in `.env`
2. **OpenAI API Key**: Set `OPENAI_API_KEY` in `.env`
3. **Pinecone Index**: Should already exist (created automatically if using `PineconeVectorService`)

## Step 1: Index Documents

Index your BeezOps documents into Pinecone:

```bash
cd synteraiq-engine
python scripts/index_beezops_docs.py --docs-dir ./kb_docs --namespace beezops_website
```

### Options

- `--docs-dir`: Directory containing documents (default: `./kb_docs`)
- `--namespace`: Pinecone namespace (default: `beezops_website`)
- `--chunk-size`: Chunk size in characters (default: 1000)
- `--overlap`: Overlap between chunks (default: 200)

### Supported File Types

- `.txt` - Plain text files
- `.md` - Markdown files
- `.docx` - Word documents (requires `python-docx`)
- `.pdf` - PDF files (requires `PyPDF2`)

### Example

```bash
# Index all documents in kb_docs/
python scripts/index_beezops_docs.py

# Index with custom settings
python scripts/index_beezops_docs.py \
  --docs-dir ./kb_docs \
  --namespace beezops_website \
  --chunk-size 1500 \
  --overlap 300
```

## Step 2: Verify Configuration

The `AssistantService` will automatically use the RAG adapter if:
1. `PINECONE_API_KEY` is set
2. `OPENAI_API_KEY` is set
3. Documents are indexed in the `beezops_website` namespace

Check logs on startup:
```
INFO - RAG retrieval adapter initialized
INFO - Using RAG retrieval adapter (Pinecone + OpenAI embeddings)
```

If RAG is not available, it will fallback to Gemini File Search:
```
WARNING - RAG infrastructure not available
INFO - Using Google File Search adapter (fallback)
```

## Step 3: Test the Adapter

The adapter is automatically used by the `/api/v1/assistant/chat` endpoint. No code changes needed!

Test with a query:
```bash
curl -X POST http://localhost:8000/api/v1/assistant/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What services does BeezOps offer?",
    "session_id": "test-123"
  }'
```

## How It Works

### Retrieval Flow

1. **User Query** → `/api/v1/assistant/chat`
2. **AssistantService** → Uses `RAGRetrievalAdapter`
3. **RAG Adapter**:
   - Generates query embedding (OpenAI)
   - Searches Pinecone (namespace: `beezops_website`)
   - Returns top-k chunks
4. **Response Generation**:
   - Uses retrieved chunks as context
   - Generates response with citations
   - Returns to user

### Namespace Isolation

Documents are stored in the `beezops_website` namespace, isolated from your internal knowledge base. This allows:
- Separate document sets
- Independent updates
- No conflicts with internal KB

## Troubleshooting

### "RAG infrastructure not available"

**Check:**
1. `PINECONE_API_KEY` is set in `.env`
2. `OPENAI_API_KEY` is set in `.env`
3. Pinecone index exists (created automatically)

**Verify:**
```python
from core_platform.services.vector import PineconeVectorService
from core_platform.services.iq_framework.components.embedding.embedder_factory import EmbedderFactory

# Should not raise errors
pinecone = PineconeVectorService()
embedder = EmbedderFactory.create_embedder("openai", {"model": "text-embedding-3-small"})
```

### "No chunks retrieved"

**Possible causes:**
1. Documents not indexed yet
2. Wrong namespace
3. Low similarity threshold

**Solutions:**
- Run indexing script: `python scripts/index_beezops_docs.py`
- Check namespace matches: `--namespace beezops_website`
- Lower similarity threshold in adapter (default: 0.0)

### "Embedding generation failed"

**Check:**
1. OpenAI API key is valid
2. API quota not exceeded
3. Network connectivity

**Verify:**
```python
from core_platform.services.iq_framework.components.embedding.embedder_factory import EmbedderFactory

embedder = EmbedderFactory.create_embedder("openai")
result = await embedder.embed_text("test query")
print(result.success, result.error)
```

## Monitoring

### Logs

The adapter logs:
- Initialization status
- Query embeddings generated
- Pinecone search results
- Chunks retrieved

Look for:
```
INFO - RAG retrieval adapter initialized
INFO - Generating embedding for query: ...
INFO - Searching Pinecone with top_k=10
INFO - Retrieved 5 chunks from RAG
```

### Metrics

Track:
- Query latency (embedding + search + LLM)
- Chunks retrieved per query
- Similarity scores
- Fallback to Gemini (if RAG unavailable)

## Cost Optimization

### Embedding Costs
- OpenAI: $0.02 per 1M tokens
- Query embedding: ~50 tokens = $0.000001
- Document embeddings: One-time cost during indexing

### Pinecone Costs
- Serverless: Pay per query
- Starter: ~$70/month (includes free tier)

### LLM Costs
- GPT-4o-mini: $0.15/$0.60 per 1M tokens
- Response: ~500 tokens = $0.0003

**Total per query**: ~$0.0003 (similar to Gemini)

## Updating Documents

To update indexed documents:

1. **Delete old vectors** (optional, Pinecone will overwrite):
```python
from core_platform.services.vector import PineconeVectorService

pinecone = PineconeVectorService()
# Delete by namespace (if needed)
# Note: Pinecone doesn't have a direct "delete namespace" API
# You'd need to delete vectors individually or recreate the index
```

2. **Re-index documents**:
```bash
python scripts/index_beezops_docs.py --docs-dir ./kb_docs
```

Pinecone will automatically update existing vectors with the same IDs.

## Next Steps

1. ✅ Index documents: `python scripts/index_beezops_docs.py`
2. ✅ Verify adapter is used (check logs)
3. ✅ Test queries
4. ✅ Monitor performance
5. ✅ Optimize chunking strategy if needed

## Comparison: RAG vs Gemini File Search

| Feature | RAG Adapter | Gemini File Search |
|---------|-------------|-------------------|
| Rate Limits | ✅ Your control | ❌ Google's limits |
| Search Quality | ✅ Hybrid (vector + BM25) | ⚠️ Vector only |
| Cost | ✅ ~$0.0003/query | ⚠️ ~$0.00025/query |
| Setup | ⚠️ Requires indexing | ✅ Automatic |
| Maintenance | ⚠️ You maintain | ✅ Google maintains |
| Customization | ✅ Full control | ⚠️ Limited |

## Support

For issues or questions:
1. Check logs for error messages
2. Verify environment variables
3. Test individual components (Pinecone, embeddings)
4. Review this guide


