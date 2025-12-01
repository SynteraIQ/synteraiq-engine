"""
Core AI Capabilities

Foundational AI components - embeddings, vectors, chunking, parsing, prompts.
"""

# Avoid eager imports of optional heavy deps; import lazily where used.
try:
    from ai_platform.core.embeddings import (  # type: ignore
        BaseEmbedding,
        EmbeddingFactory,
        OpenAIEmbedding,
        SentenceTransformersEmbedding,
        BedrockEmbedding,
    )
except Exception:
    # Optional providers may require extras; skip if missing.
    BaseEmbedding = EmbeddingFactory = OpenAIEmbedding = SentenceTransformersEmbedding = BedrockEmbedding = None  # type: ignore

try:
    from ai_platform.core.vectordb import (  # type: ignore
        BaseVectorDB,
        PineconeVectorDB,
        VectorDBFactory,
    )
except Exception:
    BaseVectorDB = PineconeVectorDB = VectorDBFactory = None  # type: ignore
from ai_platform.core.chunking import (
    BaseChunker,
    VanillaChunker,
    SlidingChunker,
    PageChunker,
    SemanticChunker,
    ChunkerFactory,
)
from ai_platform.core.extraction import (
    BaseExtractor,
    MetadataExtractor,
    PdfExtractor,
    DocxExtractor,
)
from ai_platform.core.model.embedding import (
    BaseEmbeddingConfig,
    OpenAIEmbeddingConfig,
    BedrockEmbeddingConfig,
    SentenceTransformersConfig,
    EmbeddingResult,
)
from ai_platform.core.model.vectordb import (
    VectorDBConfig,
    Vector,
    VectorQuery,
    VectorSearchResult,
    VectorOperationResult,
    VectorBatchOperation,
)
from ai_platform.core.model.chunker import (
    BaseChunkerConfig,
    VanillaChunkerConfig,
    SlidingChunkerConfig,
    PageChunkerConfig,
    SemanticChunkerConfig,
    Chunk,
    ChunkResult,
)
from ai_platform.core.model.metadata import (
    BaseFileMetadata,
    DocumentMetadata,
    PDFMetadata,
    ContentAnalysis,
)

__all__ = [
    # Embeddings (may be None if optional deps missing)
    "BaseEmbedding",
    "EmbeddingFactory",
    "OpenAIEmbedding",
    "SentenceTransformersEmbedding",
    "BedrockEmbedding",
    # Vector DB
    "BaseVectorDB",
    "PineconeVectorDB",
    "VectorDBFactory",
    "VectorDBConfig",
    "Vector",
    "VectorQuery",
    "VectorSearchResult",
    "VectorOperationResult",
    "VectorBatchOperation",
    # Chunking
    "BaseChunker",
    "VanillaChunker",
    "SlidingChunker",
    "PageChunker",
    "SemanticChunker",
    "ChunkerFactory",
    "BaseChunkerConfig",
    "VanillaChunkerConfig",
    "SlidingChunkerConfig",
    "PageChunkerConfig",
    "SemanticChunkerConfig",
    "Chunk",
    "ChunkResult",
    # Extraction
    "BaseExtractor",
    "MetadataExtractor",
    "PdfExtractor",
    "DocxExtractor",
    # Embedding models
    "BaseEmbeddingConfig",
    "OpenAIEmbeddingConfig",
    "BedrockEmbeddingConfig",
    "SentenceTransformersConfig",
    "EmbeddingResult",
    # Metadata models
    "BaseFileMetadata",
    "DocumentMetadata",
    "PDFMetadata",
    "ContentAnalysis",
]
