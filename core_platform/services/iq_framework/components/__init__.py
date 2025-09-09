"""
IQ Components - Modular processing components for the IQ Framework.

These components provide reusable processing capabilities that can be
composed into different IQ services and workflows.

Components:
- Parsing: Document parsing and content extraction
- Chunking: Text segmentation and chunking strategies
- Embedding: Vector embedding generation and management
- Indexing: Search index creation and management
- Retrieval: Information retrieval and ranking
"""

from .parsing import (
    BaseParser,
    PDFParser,
    WordParser,
    TextParser,
    ParserFactory
)

from .chunking import (
    BaseChunker,
    SemanticChunker,
    LayoutChunker,
    ChunkerFactory
)

# TODO: Implement remaining components
from .embedding import (
    BaseEmbedder,
    EmbeddingResult,
    EmbeddingCache,
    OpenAIEmbedder,
    LocalEmbedder,
    EmbedderFactory
)

from .indexing import (
    BaseIndexer,
    IndexingResult,
    SearchResult,
    VectorIndexer,
    BM25Indexer,
    HybridIndexer,
    IndexerFactory
)

from .retrieval import (
    BaseRetriever,
    RetrievalResult,
    RetrievalOptions,
    VectorRetriever,
    BM25Retriever,
    HybridRetriever,
    RetrieverFactory
)

from .storage import (
    BaseStorage,
    StorageResult,
    FileSystemStorage,
    StorageFactory
)

__all__ = [
    # Parsing components
    "BaseParser",
    "PDFParser", 
    "WordParser",
    "TextParser",
    "ParserFactory",
    
    # Chunking components
    "BaseChunker",
    "SemanticChunker",
    "LayoutChunker",
    "ChunkerFactory",
    
    # Embedding components
    "BaseEmbedder",
    "EmbeddingResult",
    "EmbeddingCache",
    "OpenAIEmbedder",
    "LocalEmbedder",
    "EmbedderFactory",
    
    # Indexing components
    "BaseIndexer",
    "IndexingResult",
    "SearchResult",
    "VectorIndexer",
    "BM25Indexer",
    "HybridIndexer",
    "IndexerFactory",
    
    # Retrieval components
    "BaseRetriever",
    "RetrievalResult",
    "RetrievalOptions",
    "VectorRetriever",
    "BM25Retriever",
    "HybridRetriever",
    "RetrieverFactory",
    
    # Storage components
    "BaseStorage",
    "StorageResult",
    "FileSystemStorage",
    "StorageFactory",
]
