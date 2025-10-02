"""
Embedding Components - Vector embedding generation and management.

Provides embedders for different models:
- OpenAI: OpenAI embedding models
- Local: Local embedding models (sentence-transformers, etc.)
- Cache: Embedding caching and management
"""

from .base_embedder import BaseEmbedder, EmbeddingResult, EmbeddingCache
from .openai_embedder import OpenAIEmbedder
from .local_embedder import LocalEmbedder
from .embedder_factory import EmbedderFactory

__all__ = [
    "BaseEmbedder",
    "EmbeddingResult",
    "EmbeddingCache",
    "OpenAIEmbedder",
    "LocalEmbedder",
    "EmbedderFactory",
]
