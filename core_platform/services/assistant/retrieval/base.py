"""
Retrieval Adapter Base Interface

Defines the interface for retrieval backends (Google File Search, Pinecone, etc.).
Allows switching retrieval implementations without changing the API surface.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class RetrievalChunk:
    """
    A chunk of retrieved content from the knowledge base.

    Attributes:
        title: Title or name of the source document
        snippet: Relevant text snippet from the source
        source: Source identifier (e.g., file name, URI, document ID)
        score: Optional relevance score (0.0 to 1.0)
        metadata: Optional additional metadata
    """
    title: str
    snippet: str
    source: str
    score: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class RetrievalResult:
    """
    Result from a retrieval operation.

    Attributes:
        chunks: List of retrieved chunks
        total_count: Total number of chunks found (may be more than returned)
        query: The original query that was used
    """
    chunks: List[RetrievalChunk]
    total_count: int
    query: str


class RetrievalAdapter(ABC):
    """
    Abstract base class for retrieval backends.

    Implementations:
    - GoogleFileSearchAdapter: Uses Gemini File Search tool
    - PineconeAdapter: Uses Pinecone vector search (future)
    - HybridAdapter: Combines multiple backends (future)
    """

    @abstractmethod
    async def retrieve(
        self,
        query: str,
        max_results: int = 10,
        **kwargs
    ) -> RetrievalResult:
        """
        Retrieve relevant chunks from the knowledge base.

        Args:
            query: Search query
            max_results: Maximum number of chunks to return
            **kwargs: Additional backend-specific parameters

        Returns:
            RetrievalResult with chunks and metadata

        Raises:
            RetrievalError: If retrieval fails
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """
        Check if the retrieval backend is available and configured.

        Returns:
            True if the backend is ready to use
        """
        pass

    @abstractmethod
    def get_name(self) -> str:
        """
        Get the name/identifier of this retrieval adapter.

        Returns:
            Adapter name (e.g., "google_file_search", "pinecone")
        """
        pass


