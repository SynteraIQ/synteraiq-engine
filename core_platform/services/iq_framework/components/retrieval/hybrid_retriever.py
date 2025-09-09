"""
Hybrid Retriever - Combined vector and text retrieval.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone
import logging

from .base_retriever import BaseRetriever, RetrievalResult, RetrievalOptions
from .vector_retriever import VectorRetriever
from .bm25_retriever import BM25Retriever
from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class HybridRetriever(BaseRetriever):
    """Hybrid retriever combining vector and BM25 search."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Hybrid settings
        self.vector_weight = self.config.get("vector_weight", 0.7)
        self.text_weight = self.config.get("text_weight", 0.3)
        self.fusion_method = self.config.get("fusion_method", "weighted")  # weighted, reciprocal_rank, comb_sum
        
        # Initialize sub-retrievers
        self.vector_retriever = VectorRetriever(config)
        self.bm25_retriever = BM25Retriever(config)
        
        # Performance settings
        self.batch_size = self.config.get("batch_size", 50)  # Smaller for hybrid operations
        self.max_results = self.config.get("max_results", 100)
        
        # Search settings
        self.vector_limit = self.config.get("vector_limit", 50)
        self.text_limit = self.config.get("text_limit", 50)
        self.final_limit = self.config.get("final_limit", 20)
    
    async def retrieve(
        self,
        query: str,
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve chunks using hybrid vector and text search.
        
        Args:
            query: Search query
            options: Retrieval options
            
        Returns:
            RetrievalResult with retrieved chunks
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not self.validate_query(query):
                return self._format_error_result(
                    "Invalid query for retrieval",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Validate options
            validated_options = self.validate_options(options)
            
            # Create options for sub-retrievers
            vector_options = RetrievalOptions(
                limit=self.vector_limit,
                offset=0,
                min_score=validated_options.min_score,
                max_score=validated_options.max_score,
                include_metadata=validated_options.include_metadata,
                include_embeddings=validated_options.include_embeddings,
                filters=validated_options.filters,
                rerank=False  # We'll handle reranking at the hybrid level
            )
            
            text_options = RetrievalOptions(
                limit=self.text_limit,
                offset=0,
                min_score=validated_options.min_score,
                max_score=validated_options.max_score,
                include_metadata=validated_options.include_metadata,
                include_embeddings=validated_options.include_embeddings,
                filters=validated_options.filters,
                rerank=False  # We'll handle reranking at the hybrid level
            )
            
            # Retrieve with vector retriever
            vector_result = await self.vector_retriever.retrieve(query, vector_options)
            
            # Retrieve with BM25 retriever
            bm25_result = await self.bm25_retriever.retrieve(query, text_options)
            
            # Combine results
            if not vector_result.success and not bm25_result.success:
                return self._format_error_result(
                    "Both vector and text retrieval failed",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Fuse results
            fused_chunks, fused_scores = self._fuse_results(
                vector_result.chunks if vector_result.success else [],
                vector_result.scores if vector_result.success else [],
                bm25_result.chunks if bm25_result.success else [],
                bm25_result.scores if bm25_result.success else []
            )
            
            # Apply limit and offset
            final_chunks, final_scores = self._apply_limit_and_offset(
                fused_chunks, fused_scores,
                validated_options.limit, validated_options.offset
            )
            
            # Rerank if requested
            if validated_options.rerank:
                final_chunks, final_scores = await self._rerank_results(
                    final_chunks, final_scores, query, validated_options
                )
            
            return self._format_retrieval_result(
                final_chunks, final_scores, len(fused_chunks),
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                {
                    "query": query,
                    "vector_results": len(vector_result.chunks) if vector_result.success else 0,
                    "bm25_results": len(bm25_result.chunks) if bm25_result.success else 0,
                    "fused_results": len(fused_chunks),
                    "vector_weight": self.vector_weight,
                    "text_weight": self.text_weight,
                    "fusion_method": self.fusion_method,
                    "reranked": validated_options.rerank
                }
            )
            
        except Exception as e:
            logger.error(f"Hybrid retrieval failed: {e}", exc_info=True)
            return self._format_error_result(
                f"Hybrid retrieval failed: {str(e)}",
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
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
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate options
            validated_options = self.validate_options(options)
            
            # Use vector retriever for ID-based retrieval (it's more efficient)
            result = await self.vector_retriever.retrieve_by_ids(chunk_ids, validated_options)
            
            # Update metadata to indicate hybrid retrieval
            if result.success:
                result.metadata["retrieval_method"] = "hybrid_id_based"
                result.metadata["vector_weight"] = self.vector_weight
                result.metadata["text_weight"] = self.text_weight
            
            return result
            
        except Exception as e:
            logger.error(f"Hybrid retrieval by IDs failed: {e}", exc_info=True)
            return self._format_error_result(
                f"Hybrid retrieval by IDs failed: {str(e)}",
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def retrieve_similar(
        self,
        chunk: Chunk,
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve chunks similar to a given chunk using hybrid search.
        
        Args:
            chunk: Reference chunk
            options: Retrieval options
            
        Returns:
            RetrievalResult with similar chunks
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not chunk or not chunk.text:
                return self._format_error_result(
                    "Invalid chunk for similarity retrieval",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Validate options
            validated_options = self.validate_options(options)
            
            # Create options for sub-retrievers
            vector_options = RetrievalOptions(
                limit=self.vector_limit,
                offset=0,
                min_score=validated_options.min_score,
                max_score=validated_options.max_score,
                include_metadata=validated_options.include_metadata,
                include_embeddings=validated_options.include_embeddings,
                filters=validated_options.filters,
                rerank=False
            )
            
            text_options = RetrievalOptions(
                limit=self.text_limit,
                offset=0,
                min_score=validated_options.min_score,
                max_score=validated_options.max_score,
                include_metadata=validated_options.include_metadata,
                include_embeddings=validated_options.include_embeddings,
                filters=validated_options.filters,
                rerank=False
            )
            
            # Retrieve similar chunks with vector retriever
            vector_result = await self.vector_retriever.retrieve_similar(chunk, vector_options)
            
            # Retrieve similar chunks with BM25 retriever
            bm25_result = await self.bm25_retriever.retrieve_similar(chunk, text_options)
            
            # Combine results
            if not vector_result.success and not bm25_result.success:
                return self._format_error_result(
                    "Both vector and text similarity retrieval failed",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Fuse results
            fused_chunks, fused_scores = self._fuse_results(
                vector_result.chunks if vector_result.success else [],
                vector_result.scores if vector_result.success else [],
                bm25_result.chunks if bm25_result.success else [],
                bm25_result.scores if bm25_result.success else []
            )
            
            # Apply limit and offset
            final_chunks, final_scores = self._apply_limit_and_offset(
                fused_chunks, fused_scores,
                validated_options.limit, validated_options.offset
            )
            
            return self._format_retrieval_result(
                final_chunks, final_scores, len(fused_chunks),
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                {
                    "reference_chunk_id": str(chunk.id),
                    "vector_results": len(vector_result.chunks) if vector_result.success else 0,
                    "bm25_results": len(bm25_result.chunks) if bm25_result.success else 0,
                    "fused_results": len(fused_chunks),
                    "vector_weight": self.vector_weight,
                    "text_weight": self.text_weight,
                    "fusion_method": self.fusion_method
                }
            )
            
        except Exception as e:
            logger.error(f"Hybrid similarity retrieval failed: {e}", exc_info=True)
            return self._format_error_result(
                f"Hybrid similarity retrieval failed: {str(e)}",
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    def _fuse_results(
        self,
        vector_chunks: List[Chunk],
        vector_scores: List[float],
        bm25_chunks: List[Chunk],
        bm25_scores: List[float]
    ) -> tuple[List[Chunk], List[float]]:
        """Fuse vector and BM25 retrieval results."""
        if self.fusion_method == "weighted":
            return self._weighted_fusion(vector_chunks, vector_scores, bm25_chunks, bm25_scores)
        elif self.fusion_method == "reciprocal_rank":
            return self._reciprocal_rank_fusion(vector_chunks, vector_scores, bm25_chunks, bm25_scores)
        elif self.fusion_method == "comb_sum":
            return self._comb_sum_fusion(vector_chunks, vector_scores, bm25_chunks, bm25_scores)
        else:
            # Default to weighted fusion
            return self._weighted_fusion(vector_chunks, vector_scores, bm25_chunks, bm25_scores)
    
    def _weighted_fusion(
        self,
        vector_chunks: List[Chunk],
        vector_scores: List[float],
        bm25_chunks: List[Chunk],
        bm25_scores: List[float]
    ) -> tuple[List[Chunk], List[float]]:
        """Weighted fusion of results."""
        # Create chunk maps
        vector_map = {str(chunk.id): (chunk, score) for chunk, score in zip(vector_chunks, vector_scores)}
        bm25_map = {str(chunk.id): (chunk, score) for chunk, score in zip(bm25_chunks, bm25_scores)}
        
        # Get all unique chunk IDs
        all_ids = set(vector_map.keys()) | set(bm25_map.keys())
        
        # Calculate fused scores
        fused_chunks = []
        fused_scores = []
        
        for chunk_id in all_ids:
            vector_chunk, vector_score = vector_map.get(chunk_id, (None, 0.0))
            bm25_chunk, bm25_score = bm25_map.get(chunk_id, (None, 0.0))
            
            # Normalize scores to [0, 1] if needed
            vector_score = min(max(vector_score, 0.0), 1.0)
            bm25_score = min(max(bm25_score, 0.0), 1.0)
            
            # Calculate weighted score
            fused_score = (self.vector_weight * vector_score) + (self.text_weight * bm25_score)
            
            # Use the chunk with more complete information
            if vector_chunk:
                chunk = vector_chunk
            else:
                chunk = bm25_chunk
            
            fused_chunks.append(chunk)
            fused_scores.append(fused_score)
        
        # Sort by fused score
        sorted_pairs = sorted(zip(fused_chunks, fused_scores), key=lambda x: x[1], reverse=True)
        sorted_chunks, sorted_scores = zip(*sorted_pairs)
        
        return list(sorted_chunks), list(sorted_scores)
    
    def _reciprocal_rank_fusion(
        self,
        vector_chunks: List[Chunk],
        vector_scores: List[float],
        bm25_chunks: List[Chunk],
        bm25_scores: List[float]
    ) -> tuple[List[Chunk], List[float]]:
        """Reciprocal rank fusion of results."""
        # Create rank maps
        vector_ranks = {str(chunk.id): rank + 1 for rank, chunk in enumerate(vector_chunks)}
        bm25_ranks = {str(chunk.id): rank + 1 for rank, chunk in enumerate(bm25_chunks)}
        
        # Get all unique chunk IDs
        all_ids = set(vector_ranks.keys()) | set(bm25_ranks.keys())
        
        # Calculate reciprocal rank scores
        fused_chunks = []
        fused_scores = []
        
        for chunk_id in all_ids:
            vector_rank = vector_ranks.get(chunk_id, float('inf'))
            bm25_rank = bm25_ranks.get(chunk_id, float('inf'))
            
            # Reciprocal rank fusion score
            rr_score = (1.0 / vector_rank) + (1.0 / bm25_rank)
            
            # Get chunk data
            if chunk_id in vector_ranks:
                chunk = vector_chunks[vector_ranks[chunk_id] - 1]
            else:
                chunk = bm25_chunks[bm25_ranks[chunk_id] - 1]
            
            fused_chunks.append(chunk)
            fused_scores.append(rr_score)
        
        # Sort by reciprocal rank score
        sorted_pairs = sorted(zip(fused_chunks, fused_scores), key=lambda x: x[1], reverse=True)
        sorted_chunks, sorted_scores = zip(*sorted_pairs)
        
        return list(sorted_chunks), list(sorted_scores)
    
    def _comb_sum_fusion(
        self,
        vector_chunks: List[Chunk],
        vector_scores: List[float],
        bm25_chunks: List[Chunk],
        bm25_scores: List[float]
    ) -> tuple[List[Chunk], List[float]]:
        """CombSUM fusion of results."""
        # Create chunk maps
        vector_map = {str(chunk.id): (chunk, score) for chunk, score in zip(vector_chunks, vector_scores)}
        bm25_map = {str(chunk.id): (chunk, score) for chunk, score in zip(bm25_chunks, bm25_scores)}
        
        # Get all unique chunk IDs
        all_ids = set(vector_map.keys()) | set(bm25_map.keys())
        
        # Calculate combined scores
        fused_chunks = []
        fused_scores = []
        
        for chunk_id in all_ids:
            vector_chunk, vector_score = vector_map.get(chunk_id, (None, 0.0))
            bm25_chunk, bm25_score = bm25_map.get(chunk_id, (None, 0.0))
            
            # Simple sum of scores
            combined_score = vector_score + bm25_score
            
            # Use the chunk with more complete information
            if vector_chunk:
                chunk = vector_chunk
            else:
                chunk = bm25_chunk
            
            fused_chunks.append(chunk)
            fused_scores.append(combined_score)
        
        # Sort by combined score
        sorted_pairs = sorted(zip(fused_chunks, fused_scores), key=lambda x: x[1], reverse=True)
        sorted_chunks, sorted_scores = zip(*sorted_pairs)
        
        return list(sorted_chunks), list(sorted_scores)
    
    def get_retriever_type(self) -> str:
        """Get the type of retriever."""
        return "hybrid"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported retrieval features."""
        return [
            "hybrid_retrieval",
            "vector_similarity_search",
            "bm25_text_search",
            "weighted_fusion",
            "reciprocal_rank_fusion",
            "comb_sum_fusion",
            "metadata_filtering",
            "reranking",
            "similarity_search"
        ]
