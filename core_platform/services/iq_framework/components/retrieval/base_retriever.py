"""
Base Retriever - Abstract base class for information retrieval.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID
from datetime import datetime, timezone
import logging

from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class RetrievalResult:
    """Result of retrieval operation."""
    
    def __init__(
        self,
        success: bool,
        chunks: Optional[List[Chunk]] = None,
        scores: Optional[List[float]] = None,
        total_count: int = 0,
        error: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.chunks = chunks or []
        self.scores = scores or []
        self.total_count = total_count
        self.error = error
        self.processing_time_ms = processing_time_ms or 0.0
        self.metadata = metadata or {}

class RetrievalOptions:
    """Options for retrieval operations."""
    
    def __init__(
        self,
        limit: int = 20,
        offset: int = 0,
        min_score: float = 0.0,
        max_score: float = 1.0,
        include_metadata: bool = True,
        include_embeddings: bool = False,
        filters: Optional[Dict[str, Any]] = None,
        rerank: bool = False,
        rerank_model: Optional[str] = None
    ):
        self.limit = limit
        self.offset = offset
        self.min_score = min_score
        self.max_score = max_score
        self.include_metadata = include_metadata
        self.include_embeddings = include_embeddings
        self.filters = filters or {}
        self.rerank = rerank
        self.rerank_model = rerank_model

class BaseRetriever(ABC):
    """Abstract base class for information retrieval."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        
        # Retrieval settings
        self.default_limit = self.config.get("default_limit", 20)
        self.max_limit = self.config.get("max_limit", 100)
        self.default_min_score = self.config.get("default_min_score", 0.0)
        
        # Performance settings
        self.timeout_seconds = self.config.get("timeout_seconds", 30)
        self.retry_attempts = self.config.get("retry_attempts", 3)
        
        # Reranking settings
        self.enable_reranking = self.config.get("enable_reranking", False)
        self.rerank_model = self.config.get("rerank_model", "default")
        self.rerank_limit = self.config.get("rerank_limit", 100)
    
    @abstractmethod
    async def retrieve(
        self,
        query: str,
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve relevant chunks for a query.
        
        Args:
            query: Search query
            options: Retrieval options
            
        Returns:
            RetrievalResult with retrieved chunks
        """
        pass
    
    @abstractmethod
    async def retrieve_by_ids(
        self,
        chunk_ids: List[UUID],
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve chunks by their IDs.
        
        Args:
            chunk_ids: List of chunk IDs to retrieve
            options: Retrieval options
            
        Returns:
            RetrievalResult with retrieved chunks
        """
        pass
    
    @abstractmethod
    async def retrieve_similar(
        self,
        chunk: Chunk,
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve chunks similar to a given chunk.
        
        Args:
            chunk: Reference chunk
            options: Retrieval options
            
        Returns:
            RetrievalResult with similar chunks
        """
        pass
    
    @abstractmethod
    def get_retriever_type(self) -> str:
        """Get the type of retriever."""
        pass
    
    @abstractmethod
    def get_supported_features(self) -> List[str]:
        """Get list of supported retrieval features."""
        pass
    
    def validate_options(self, options: Optional[RetrievalOptions]) -> RetrievalOptions:
        """
        Validate and normalize retrieval options.
        
        Args:
            options: Raw retrieval options
            
        Returns:
            Validated retrieval options
        """
        if not options:
            return RetrievalOptions(
                limit=self.default_limit,
                min_score=self.default_min_score
            )
        
        # Validate limit
        if options.limit <= 0:
            options.limit = self.default_limit
        elif options.limit > self.max_limit:
            options.limit = self.max_limit
        
        # Validate offset
        if options.offset < 0:
            options.offset = 0
        
        # Validate score range
        if options.min_score < 0.0:
            options.min_score = 0.0
        if options.max_score > 1.0:
            options.max_score = 1.0
        if options.min_score > options.max_score:
            options.min_score = options.max_score
        
        return options
    
    def validate_query(self, query: str) -> bool:
        """Validate search query."""
        if not query or not query.strip():
            self.logger.warning("Empty or whitespace-only query")
            return False
        
        if len(query) > 1000:  # Reasonable query length limit
            self.logger.warning(f"Query too long: {len(query)} characters")
            return False
        
        return True
    
    def _filter_chunks_by_score(
        self,
        chunks: List[Chunk],
        scores: List[float],
        min_score: float,
        max_score: float
    ) -> Tuple[List[Chunk], List[float]]:
        """Filter chunks by score range."""
        if len(chunks) != len(scores):
            self.logger.warning("Mismatch between chunks and scores length")
            return chunks, scores
        
        filtered_chunks = []
        filtered_scores = []
        
        for chunk, score in zip(chunks, scores):
            if min_score <= score <= max_score:
                filtered_chunks.append(chunk)
                filtered_scores.append(score)
        
        return filtered_chunks, filtered_scores
    
    def _apply_limit_and_offset(
        self,
        chunks: List[Chunk],
        scores: List[float],
        limit: int,
        offset: int
    ) -> Tuple[List[Chunk], List[float]]:
        """Apply limit and offset to results."""
        if len(chunks) != len(scores):
            self.logger.warning("Mismatch between chunks and scores length")
            return chunks, scores
        
        # Apply offset
        if offset > 0:
            chunks = chunks[offset:]
            scores = scores[offset:]
        
        # Apply limit
        if limit > 0 and len(chunks) > limit:
            chunks = chunks[:limit]
            scores = scores[:limit]
        
        return chunks, scores
    
    async def _rerank_results(
        self,
        chunks: List[Chunk],
        scores: List[float],
        query: str,
        options: RetrievalOptions
    ) -> Tuple[List[Chunk], List[float]]:
        """Rerank results using a reranking model."""
        if not options.rerank or not self.enable_reranking:
            return chunks, scores
        
        try:
            # This is a placeholder for reranking implementation
            # Actual implementation would use a reranking model
            self.logger.info(f"Reranking {len(chunks)} results for query: {query[:50]}...")
            
            # For now, just return the original results
            return chunks, scores
            
        except Exception as e:
            self.logger.error(f"Reranking failed: {e}")
            return chunks, scores
    
    def _format_retrieval_result(
        self,
        chunks: List[Chunk],
        scores: List[float],
        total_count: int,
        processing_time_ms: float,
        metadata: Optional[Dict[str, Any]] = None
    ) -> RetrievalResult:
        """Format retrieval result."""
        return RetrievalResult(
            success=True,
            chunks=chunks,
            scores=scores,
            total_count=total_count,
            processing_time_ms=processing_time_ms,
            metadata=metadata or {}
        )
    
    def _format_error_result(
        self,
        error: str,
        processing_time_ms: float
    ) -> RetrievalResult:
        """Format error result."""
        return RetrievalResult(
            success=False,
            error=error,
            processing_time_ms=processing_time_ms
        )
    
    def get_retriever_info(self) -> Dict[str, Any]:
        """Get retriever information and capabilities."""
        return {
            "retriever_class": self.__class__.__name__,
            "retriever_type": self.get_retriever_type(),
            "supported_features": self.get_supported_features(),
            "default_limit": self.default_limit,
            "max_limit": self.max_limit,
            "default_min_score": self.default_min_score,
            "enable_reranking": self.enable_reranking,
            "rerank_model": self.rerank_model,
            "config": self.config
        }

