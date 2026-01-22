"""
Retrieval Adapters

Pluggable retrieval backends for knowledge base grounding.
"""

from .base import RetrievalAdapter, RetrievalResult, RetrievalChunk
from .google_file_search import GoogleFileSearchAdapter

__all__ = [
    "RetrievalAdapter",
    "RetrievalResult",
    "RetrievalChunk",
    "GoogleFileSearchAdapter",
]


