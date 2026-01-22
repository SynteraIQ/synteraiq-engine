# RAG Adapter Initialization Flow

## How Environment Variable Checking Works

The RAG adapter uses **lazy initialization** with **dynamic availability checking**. Here's the complete flow:

## Initialization Flow

```
┌─────────────────────────────────────────────────────────────┐
│ 1. AssistantService.__init__()                              │
│    - Called when service starts                             │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. Creates RAGRetrievalAdapter()                            │
│    - No adapter provided, so creates new one                │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. RAGRetrievalAdapter.__init__()                           │
│    - Calls _is_rag_available()                               │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. _is_rag_available() Function                             │
│                                                              │
│    Step 4a: Check PINECONE_API_KEY                          │
│    ┌────────────────────────────────────────┐              │
│    │ import os                                │              │
│    │ if not os.getenv("PINECONE_API_KEY"):   │              │
│    │     return False, None, None            │              │
│    └────────────────────────────────────────┘              │
│                                                              │
│    Step 4b: Try to Create PineconeService                   │
│    ┌────────────────────────────────────────┐              │
│    │ pinecone_service = PineconeVectorService()│           │
│    │   ↓                                      │              │
│    │ PineconeVectorService.__init__()        │              │
│    │   - Reads PINECONE_API_KEY              │              │
│    │   - Reads PINECONE_ENVIRONMENT          │              │
│    │   - Reads PINECONE_INDEX_NAME           │              │
│    │   - Creates Pinecone client             │              │
│    │   - Ensures index exists                │              │
│    └────────────────────────────────────────┘              │
│                                                              │
│    Step 4c: Try to Create Embedder                          │
│    ┌────────────────────────────────────────┐              │
│    │ embedder = EmbedderFactory.create_embedder()│          │
│    │   ↓                                      │              │
│    │ OpenAIEmbedder.__init__()               │              │
│    │   - Reads OPENAI_API_KEY (from config)  │              │
│    │   - Creates OpenAI client               │              │
│    └────────────────────────────────────────┘              │
│                                                              │
│    Step 4d: Return Results                                  │
│    ┌────────────────────────────────────────┐              │
│    │ if both succeed:                       │              │
│    │     return True, pinecone_service, embedder│          │
│    │ else:                                   │              │
│    │     return False, None, None           │              │
│    └────────────────────────────────────────┘              │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. RAGRetrievalAdapter Sets Flags                            │
│                                                              │
│    if is_available:                                          │
│        self._pinecone_service = pinecone_service            │
│        self._embedder = embedder                            │
│        self._is_available_flag = True                       │
│        logger.info("RAG retrieval adapter initialized")     │
│    else:                                                     │
│        self._is_available_flag = False                      │
│        logger.warning("RAG infrastructure not available")    │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│ 6. AssistantService Checks Availability                     │
│                                                              │
│    if rag_adapter.is_available():                           │
│        retrieval_adapter = rag_adapter                     │
│        logger.info("Using RAG retrieval adapter")          │
│    else:                                                     │
│        retrieval_adapter = GoogleFileSearchAdapter()        │
│        logger.info("Using Google File Search (fallback)")   │
└─────────────────────────────────────────────────────────────┘
```

## Environment Variables Checked

### Required for RAG Adapter

1. **`PINECONE_API_KEY`** (Required)
   - Checked by: `_is_rag_available()` → `os.getenv("PINECONE_API_KEY")`
   - Used by: `PineconeVectorService.__init__()`
   - Purpose: Authenticate with Pinecone API

2. **`OPENAI_API_KEY`** (Required)
   - Checked by: `OpenAIEmbedder.__init__()` (via config)
   - Used by: EmbedderFactory → OpenAIEmbedder
   - Purpose: Generate embeddings for queries and documents

### Optional Environment Variables

3. **`PINECONE_ENVIRONMENT`** (Optional, default: `"us-east-1"`)
   - Used by: `PineconeVectorService.__init__()`
   - Purpose: Specify Pinecone region

4. **`PINECONE_INDEX_NAME`** (Optional, default: `"synteraiq-knowledge"`)
   - Used by: `PineconeVectorService.__init__()`
   - Purpose: Specify which Pinecone index to use

## Code Locations

### 1. Availability Check Function

**File**: `core_platform/services/assistant/retrieval/rag_adapter.py`

```python
def _is_rag_available() -> tuple[bool, Optional[Any], Optional[Any]]:
    # Step 1: Check PINECONE_API_KEY
    if not os.getenv("PINECONE_API_KEY"):
        return False, None, None

    # Step 2: Try to create PineconeService
    try:
        pinecone_service = PineconeVectorService()  # Reads env vars
    except Exception:
        return False, None, None

    # Step 3: Try to create Embedder
    embedder = EmbedderFactory.create_embedder("openai", {...})
    if not embedder:
        return False, None, None

    # Step 4: Success!
    return True, pinecone_service, embedder
```

### 2. Pinecone Service Initialization

**File**: `core_platform/services/vector/pinecone_service.py`

```python
class PineconeVectorService:
    def __init__(self, api_key: Optional[str] = None, ...):
        # Reads from environment if not provided
        self.api_key = api_key or os.getenv("PINECONE_API_KEY")
        self.environment = environment or os.getenv("PINECONE_ENVIRONMENT", "us-east-1")
        self.index_name = os.getenv("PINECONE_INDEX_NAME", "synteraiq-knowledge")

        # Raises ValueError if PINECONE_API_KEY is missing
        if not self.api_key:
            raise ValueError("PINECONE_API_KEY environment variable is required")
```

### 3. Embedder Initialization

**File**: `core_platform/services/iq_framework/components/embedding/openai_embedder.py`

```python
class OpenAIEmbedder(BaseEmbedder):
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        # Reads OPENAI_API_KEY from config or environment
        self.api_key = self.config.get("api_key") or os.getenv("OPENAI_API_KEY")

        # Creates OpenAI client
        self._client = openai.OpenAI(api_key=self.api_key)
```

## When Does Checking Happen?

### ✅ At Service Startup

- When `AssistantService` is first instantiated
- Happens **once** when the service starts
- Results are cached in the adapter instance

### ✅ Lazy Evaluation

- **Not** checked on every request
- **Only** checked during initialization
- If unavailable, falls back to Gemini immediately

## Example Scenarios

### Scenario 1: Both Available

```bash
# .env file
PINECONE_API_KEY=pc-xxxxx
OPENAI_API_KEY=sk-xxxxx
```

**Result:**
```
INFO - RAG retrieval adapter initialized
INFO - Using RAG retrieval adapter (Pinecone + OpenAI embeddings)
```

### Scenario 2: Missing PINECONE_API_KEY

```bash
# .env file
# PINECONE_API_KEY not set
OPENAI_API_KEY=sk-xxxxx
```

**Result:**
```
DEBUG - PINECONE_API_KEY not set
WARNING - RAG infrastructure not available
INFO - Using Google File Search adapter (fallback)
```

### Scenario 3: Missing OPENAI_API_KEY

```bash
# .env file
PINECONE_API_KEY=pc-xxxxx
# OPENAI_API_KEY not set
```

**Result:**
```
DEBUG - Failed to create OpenAI embedder
WARNING - RAG infrastructure not available
INFO - Using Google File Search adapter (fallback)
```

### Scenario 4: Both Missing

```bash
# .env file
# PINECONE_API_KEY not set
# OPENAI_API_KEY not set
```

**Result:**
```
DEBUG - PINECONE_API_KEY not set
WARNING - RAG infrastructure not available
INFO - Using Google File Search adapter (fallback)
```

## Testing Availability

You can test if RAG is available:

```python
from core_platform.services.assistant.retrieval.rag_adapter import RAGRetrievalAdapter

adapter = RAGRetrievalAdapter()
if adapter.is_available():
    print("✅ RAG is available")
else:
    print("❌ RAG is not available")
```

## Key Points

1. **Environment variables are checked at initialization time**, not on every request
2. **Graceful fallback**: If RAG unavailable, automatically uses Gemini File Search
3. **No breaking changes**: Service works with or without RAG configured
4. **Lazy loading**: Services are only created if environment variables are present
5. **Error handling**: Missing variables don't crash the service, just disable RAG

## Debugging

To see what's happening, check logs:

```bash
# Look for these log messages:
grep "RAG retrieval adapter" logs/app.log
grep "PINECONE_API_KEY" logs/app.log
grep "Using RAG retrieval adapter" logs/app.log
```

Or set log level to DEBUG:
```python
logging.getLogger("core_platform.services.assistant.retrieval").setLevel(logging.DEBUG)
```


