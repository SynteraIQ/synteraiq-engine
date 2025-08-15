"""
Chunking Module for RAG Pipeline

Provides various chunking strategies for splitting documents into
optimal pieces for vector embedding and retrieval.
"""

from .base_chunker import (
    Chunk,
    ChunkMetadata,
    BaseChunker,
    ChunkerConfig
)

from .fixed_chunker import (
    FixedChunker,
    FixedChunkerConfig
)

from .semantic_chunker import (
    SemanticChunker,
    SemanticChunkerConfig
)

from .adaptive_chunker import (
    AdaptiveChunker,
    AdaptiveChunkerConfig
)

__all__ = [
    # Base classes
    'Chunk',
    'ChunkMetadata',
    'BaseChunker',
    'ChunkerConfig',
    
    # Fixed chunker
    'FixedChunker',
    'FixedChunkerConfig',
    
    # Semantic chunker
    'SemanticChunker',
    'SemanticChunkerConfig',
    
    # Adaptive chunker
    'AdaptiveChunker',
    'AdaptiveChunkerConfig'
]