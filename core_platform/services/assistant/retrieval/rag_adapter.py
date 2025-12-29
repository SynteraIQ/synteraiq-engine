"""
RAG Retrieval Adapter

Implements RetrievalAdapter using your existing RAG infrastructure:
- Pinecone vector database
- OpenAI embeddings
- Hybrid search capabilities
"""

import logging
from typing import List, Optional, Dict, Any

from .base import RetrievalAdapter, RetrievalResult, RetrievalChunk

# Initialize logger early
logger = logging.getLogger(__name__)


def _is_rag_available() -> tuple[bool, Optional[Any], Optional[Any]]:
    """
    Dynamically check if RAG infrastructure is available.

    Returns:
        Tuple of (is_available: bool, pinecone_service, embedder)
        If not available, returns (False, None, None)
    """
    try:
        from core_platform.services.vector import PineconeVectorService
        from core_platform.services.iq_framework.components.embedding.embedder_factory import EmbedderFactory

        # Check if Pinecone is configured
        import os
        if not os.getenv("PINECONE_API_KEY"):
            logger.debug("PINECONE_API_KEY not set")
            return False, None, None

        # Try to create services
        try:
            pinecone_service = PineconeVectorService()
            embedder = EmbedderFactory.create_embedder("openai", {
                "model": "text-embedding-3-small",
                "dimensions": 1536
            })

            if not embedder:
                logger.debug("Failed to create OpenAI embedder")
                return False, None, None

            return True, pinecone_service, embedder
        except Exception as e:
            logger.debug(f"Failed to initialize RAG services: {e}")
            return False, None, None

    except ImportError as e:
        logger.debug(f"RAG dependencies not available: {e}")
        return False, None, None


class RAGRetrievalAdapter(RetrievalAdapter):
    """
    Retrieval adapter using your existing RAG infrastructure.

    Uses:
    - Pinecone vector database for storage
    - OpenAI embeddings (text-embedding-3-small)
    - Vector similarity search

    Namespace: "beezops_website" (isolated from internal knowledge base)
    """

    def __init__(self, namespace: str = "beezops_website"):
        """
        Initialize RAG retrieval adapter.

        Args:
            namespace: Pinecone namespace for BeezOps documents (default: "beezops_website")
        """
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        self.namespace = namespace
        self._pinecone_service = None
        self._embedder = None
        self._is_available_flag = False

        # Dynamic availability check
        is_available, pinecone_service, embedder = _is_rag_available()

        if is_available and pinecone_service and embedder:
            self._pinecone_service = pinecone_service
            self._embedder = embedder
            self._is_available_flag = True

            self.logger.info(
                "RAG retrieval adapter initialized",
                extra={
                    "namespace": self.namespace,
                    "embedder": "openai-text-embedding-3-small",
                    "vector_db": "pinecone"
                }
            )
        else:
            self.logger.warning(
                "RAG infrastructure not available",
                extra={
                    "namespace": self.namespace,
                    "reason": "Pinecone or embedder not configured"
                }
            )
            self._is_available_flag = False

    def is_available(self) -> bool:
        """
        Check if RAG infrastructure is available and configured.

        Returns:
            True if Pinecone and embedder are available
        """
        return self._is_available_flag

    def get_name(self) -> str:
        """
        Get the name of this retrieval adapter.

        Returns:
            Adapter name
        """
        return "rag_pinecone"

    async def retrieve(
        self,
        query: str,
        max_results: int = 10,
        **kwargs
    ) -> RetrievalResult:
        """
        Retrieve relevant chunks from Pinecone using vector similarity.

        Args:
            query: Search query
            max_results: Maximum number of chunks to return
            **kwargs: Additional parameters (e.g., similarity_threshold)

        Returns:
            RetrievalResult with chunks and metadata
        """
        if not self.is_available():
            self.logger.warning("RAG adapter not available, returning empty result")
            return RetrievalResult(
                chunks=[],
                total_count=0,
                query=query
            )

        try:
            # Step 1: Generate query embedding
            self.logger.debug(f"Generating embedding for query: {query[:50]}...")

            # Use the embedder's embed_text method
            embed_result = await self._embedder.embed_text(query, {"type": "query"})

            # Extract embedding vector from EmbeddingResult
            if not embed_result.success:
                self.logger.error(f"Failed to generate embedding: {embed_result.error}")
                return RetrievalResult(chunks=[], total_count=0, query=query)

            if not embed_result.embeddings or len(embed_result.embeddings) == 0:
                self.logger.error("Embed result has no embeddings")
                return RetrievalResult(chunks=[], total_count=0, query=query)

            query_embedding = embed_result.embeddings[0]

            # Ensure it's a list
            if not isinstance(query_embedding, list):
                query_embedding = list(query_embedding)

            # Step 2: Search Pinecone
            similarity_threshold = kwargs.get("similarity_threshold", 0.0)

            self.logger.debug(
                f"Searching Pinecone with top_k={max_results}, threshold={similarity_threshold}"
            )

            search_results = await self._pinecone_service.search_vectors(
                query_vector=query_embedding,
                top_k=max_results,
                namespace=self.namespace
            )

            # Step 3: Filter by similarity threshold and format as RetrievalChunks
            chunks = []
            for result in search_results:
                if result.score >= similarity_threshold:
                    # Extract metadata
                    metadata = result.metadata or {}

                    # Get text snippet (could be in metadata or we need to fetch it)
                    snippet = metadata.get("text", metadata.get("snippet", ""))
                    if not snippet and metadata.get("chunk_id"):
                        # If we only have chunk_id, we might need to fetch the full text
                        # For now, use a placeholder
                        snippet = f"Chunk {metadata.get('chunk_id', 'unknown')}"

                    # Filter out corrupted chunks (e.g., RTF formatting codes that are mostly zeros or non-text)
                    if snippet:
                        # Check if snippet is mostly non-readable (zeros, formatting codes, etc.)
                        non_text_ratio = (snippet.count('0') + snippet.count('\\') + snippet.count('{') + snippet.count('}')) / max(len(snippet), 1)
                        if non_text_ratio > 0.5:  # More than 50% non-text characters
                            self.logger.warning(
                                f"Skipping corrupted chunk (non-text ratio: {non_text_ratio:.2f})",
                                extra={"chunk_id": result.id, "snippet_preview": snippet[:50]}
                            )
                            continue

                        # Check if snippet is too short or empty after cleaning
                        cleaned_snippet = ' '.join(snippet.split())
                        if len(cleaned_snippet) < 10:
                            self.logger.warning(f"Skipping chunk with insufficient text", extra={"chunk_id": result.id})
                            continue

                        snippet = cleaned_snippet

                    # Get title/source
                    title = metadata.get("title", metadata.get("source", "Document"))
                    source = metadata.get("source", metadata.get("file_name", "unknown"))

                    chunks.append(RetrievalChunk(
                        title=title,
                        snippet=snippet[:500] if len(snippet) > 500 else snippet,  # Limit snippet length
                        source=source,
                        score=result.score,
                        metadata={
                            **metadata,
                            "chunk_id": result.id,
                            "similarity_score": result.score
                        }
                    ))

            self.logger.info(
                f"Retrieved {len(chunks)} chunks from RAG",
                extra={
                    "query": query[:50],
                    "namespace": self.namespace,
                    "total_results": len(search_results),
                    "filtered_results": len(chunks)
                }
            )

            return RetrievalResult(
                chunks=chunks,
                total_count=len(chunks),
                query=query
            )

        except Exception as e:
            self.logger.error(
                f"Error retrieving from RAG: {e}",
                exc_info=True,
                extra={"query": query[:50], "namespace": self.namespace}
            )
            # Return empty result instead of raising
            return RetrievalResult(
                chunks=[],
                total_count=0,
                query=query
            )

