"""
Hybrid Indexer - Combined vector and text search indexing.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone
import logging

from .base_indexer import BaseIndexer, IndexingResult, SearchResult
from .vector_indexer import VectorIndexer
from .bm25_indexer import BM25Indexer
from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class HybridIndexer(BaseIndexer):
    """Hybrid indexer combining vector and BM25 search."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Hybrid settings
        self.vector_weight = self.config.get("vector_weight", 0.7)
        self.text_weight = self.config.get("text_weight", 0.3)
        self.fusion_method = self.config.get("fusion_method", "weighted")  # weighted, reciprocal_rank, comb_sum
        
        # Initialize sub-indexers
        self.vector_indexer = VectorIndexer(config)
        self.bm25_indexer = BM25Indexer(config)
        
        # Performance settings
        self.batch_size = self.config.get("batch_size", 50)  # Smaller for hybrid operations
        self.max_results = self.config.get("max_results", 100)
        
        # Search settings
        self.vector_limit = self.config.get("vector_limit", 50)
        self.text_limit = self.config.get("text_limit", 50)
        self.final_limit = self.config.get("final_limit", 20)
    
    async def create_index(
        self,
        index_name: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Create hybrid search indexes.
        
        Args:
            index_name: Name of the index to create
            settings: Index settings and mappings
            
        Returns:
            True if indexes were created successfully
        """
        try:
            # Create vector index
            vector_success = await self.vector_indexer.create_index(
                f"{index_name}_vector" if index_name else None,
                settings
            )
            
            # Create BM25 index
            bm25_success = await self.bm25_indexer.create_index(
                f"{index_name}_bm25" if index_name else None,
                settings
            )
            
            success = vector_success and bm25_success
            
            if success:
                logger.info(f"Created hybrid indexes: {index_name}")
            else:
                logger.error(f"Failed to create hybrid indexes: {index_name}")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to create hybrid indexes: {e}")
            return False
    
    async def delete_index(
        self,
        index_name: Optional[str] = None
    ) -> bool:
        """
        Delete hybrid search indexes.
        
        Args:
            index_name: Name of the index to delete
            
        Returns:
            True if indexes were deleted successfully
        """
        try:
            # Delete vector index
            vector_success = await self.vector_indexer.delete_index(
                f"{index_name}_vector" if index_name else None
            )
            
            # Delete BM25 index
            bm25_success = await self.bm25_indexer.delete_index(
                f"{index_name}_bm25" if index_name else None
            )
            
            success = vector_success and bm25_success
            
            if success:
                logger.info(f"Deleted hybrid indexes: {index_name}")
            else:
                logger.error(f"Failed to delete hybrid indexes: {index_name}")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to delete hybrid indexes: {e}")
            return False
    
    async def index_chunks(
        self,
        chunks: List[Chunk],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Index chunks with hybrid search.
        
        Args:
            chunks: List of chunks to index
            index_name: Name of the index to use
            
        Returns:
            IndexingResult with indexing status
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Index with vector indexer
            vector_result = await self.vector_indexer.index_chunks(
                chunks, f"{index_name}_vector" if index_name else None
            )
            
            # Index with BM25 indexer
            bm25_result = await self.bm25_indexer.index_chunks(
                chunks, f"{index_name}_bm25" if index_name else None
            )
            
            # Determine overall success
            success = vector_result.success and bm25_result.success
            indexed_count = min(vector_result.indexed_count, bm25_result.indexed_count)
            
            return IndexingResult(
                success=success,
                indexed_count=indexed_count,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "vector_indexed": vector_result.indexed_count,
                    "bm25_indexed": bm25_result.indexed_count,
                    "vector_weight": self.vector_weight,
                    "text_weight": self.text_weight,
                    "fusion_method": self.fusion_method
                }
            )
            
        except Exception as e:
            logger.error(f"Hybrid indexing failed: {e}", exc_info=True)
            return IndexingResult(
                success=False,
                error=f"Hybrid indexing failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def search(
        self,
        query: str,
        index_name: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 20,
        offset: int = 0
    ) -> SearchResult:
        """
        Search using hybrid vector and text search.
        
        Args:
            query: Search query
            index_name: Name of the index to search
            filters: Search filters
            limit: Maximum number of results
            offset: Result offset
            
        Returns:
            SearchResult with hybrid search results
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Search with vector indexer
            vector_result = await self.vector_indexer.search(
                query,
                f"{index_name}_vector" if index_name else None,
                filters,
                self.vector_limit,
                0
            )
            
            # Search with BM25 indexer
            bm25_result = await self.bm25_indexer.search(
                query,
                f"{index_name}_bm25" if index_name else None,
                filters,
                self.text_limit,
                0
            )
            
            # Combine results
            if not vector_result.success and not bm25_result.success:
                return SearchResult(
                    success=False,
                    error="Both vector and text search failed"
                )
            
            # Fuse results
            fused_results = self._fuse_results(
                vector_result.results if vector_result.success else [],
                bm25_result.results if bm25_result.success else []
            )
            
            # Apply limit and offset
            final_results = fused_results[offset:offset + limit]
            
            return SearchResult(
                success=True,
                results=final_results,
                total_count=len(fused_results),
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "vector_results": len(vector_result.results) if vector_result.success else 0,
                    "bm25_results": len(bm25_result.results) if bm25_result.success else 0,
                    "fused_results": len(fused_results),
                    "vector_weight": self.vector_weight,
                    "text_weight": self.text_weight,
                    "fusion_method": self.fusion_method
                }
            )
            
        except Exception as e:
            logger.error(f"Hybrid search failed: {e}", exc_info=True)
            return SearchResult(
                success=False,
                error=f"Hybrid search failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def delete_chunks(
        self,
        chunk_ids: List[UUID],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Delete chunks from hybrid indexes.
        
        Args:
            chunk_ids: List of chunk IDs to delete
            index_name: Name of the index to use
            
        Returns:
            IndexingResult with deletion status
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Delete from vector index
            vector_result = await self.vector_indexer.delete_chunks(
                chunk_ids, f"{index_name}_vector" if index_name else None
            )
            
            # Delete from BM25 index
            bm25_result = await self.bm25_indexer.delete_chunks(
                chunk_ids, f"{index_name}_bm25" if index_name else None
            )
            
            # Determine overall success
            success = vector_result.success and bm25_result.success
            deleted_count = min(vector_result.indexed_count, bm25_result.indexed_count)
            
            return IndexingResult(
                success=success,
                indexed_count=deleted_count,  # Reusing field for deleted count
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "vector_deleted": vector_result.indexed_count,
                    "bm25_deleted": bm25_result.indexed_count
                }
            )
            
        except Exception as e:
            logger.error(f"Hybrid deletion failed: {e}", exc_info=True)
            return IndexingResult(
                success=False,
                error=f"Hybrid deletion failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    def _fuse_results(
        self,
        vector_results: List[Dict[str, Any]],
        bm25_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Fuse vector and BM25 search results."""
        if self.fusion_method == "weighted":
            return self._weighted_fusion(vector_results, bm25_results)
        elif self.fusion_method == "reciprocal_rank":
            return self._reciprocal_rank_fusion(vector_results, bm25_results)
        elif self.fusion_method == "comb_sum":
            return self._comb_sum_fusion(vector_results, bm25_results)
        else:
            # Default to weighted fusion
            return self._weighted_fusion(vector_results, bm25_results)
    
    def _weighted_fusion(
        self,
        vector_results: List[Dict[str, Any]],
        bm25_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Weighted fusion of results."""
        # Create result maps
        vector_map = {result["id"]: result for result in vector_results}
        bm25_map = {result["id"]: result for result in bm25_results}
        
        # Get all unique IDs
        all_ids = set(vector_map.keys()) | set(bm25_map.keys())
        
        # Calculate fused scores
        fused_results = []
        for chunk_id in all_ids:
            vector_score = vector_map.get(chunk_id, {}).get("score", 0.0)
            bm25_score = bm25_map.get(chunk_id, {}).get("score", 0.0)
            
            # Normalize scores to [0, 1] if needed
            vector_score = min(max(vector_score, 0.0), 1.0)
            bm25_score = min(max(bm25_score, 0.0), 1.0)
            
            # Calculate weighted score
            fused_score = (self.vector_weight * vector_score) + (self.text_weight * bm25_score)
            
            # Use the result with more complete information
            if chunk_id in vector_map:
                result = vector_map[chunk_id].copy()
            else:
                result = bm25_map[chunk_id].copy()
            
            result["score"] = fused_score
            result["vector_score"] = vector_score
            result["bm25_score"] = bm25_score
            
            fused_results.append(result)
        
        # Sort by fused score
        fused_results.sort(key=lambda x: x["score"], reverse=True)
        
        return fused_results
    
    def _reciprocal_rank_fusion(
        self,
        vector_results: List[Dict[str, Any]],
        bm25_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Reciprocal rank fusion of results."""
        # Create rank maps
        vector_ranks = {result["id"]: rank + 1 for rank, result in enumerate(vector_results)}
        bm25_ranks = {result["id"]: rank + 1 for rank, result in enumerate(bm25_results)}
        
        # Get all unique IDs
        all_ids = set(vector_ranks.keys()) | set(bm25_ranks.keys())
        
        # Calculate reciprocal rank scores
        fused_results = []
        for chunk_id in all_ids:
            vector_rank = vector_ranks.get(chunk_id, float('inf'))
            bm25_rank = bm25_ranks.get(chunk_id, float('inf'))
            
            # Reciprocal rank fusion score
            rr_score = (1.0 / vector_rank) + (1.0 / bm25_rank)
            
            # Get result data
            if chunk_id in vector_ranks:
                result = vector_results[vector_ranks[chunk_id] - 1].copy()
            else:
                result = bm25_results[bm25_ranks[chunk_id] - 1].copy()
            
            result["score"] = rr_score
            result["vector_rank"] = vector_rank if vector_rank != float('inf') else None
            result["bm25_rank"] = bm25_rank if bm25_rank != float('inf') else None
            
            fused_results.append(result)
        
        # Sort by reciprocal rank score
        fused_results.sort(key=lambda x: x["score"], reverse=True)
        
        return fused_results
    
    def _comb_sum_fusion(
        self,
        vector_results: List[Dict[str, Any]],
        bm25_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """CombSUM fusion of results."""
        # Create result maps
        vector_map = {result["id"]: result for result in vector_results}
        bm25_map = {result["id"]: result for result in bm25_results}
        
        # Get all unique IDs
        all_ids = set(vector_map.keys()) | set(bm25_map.keys())
        
        # Calculate combined scores
        fused_results = []
        for chunk_id in all_ids:
            vector_score = vector_map.get(chunk_id, {}).get("score", 0.0)
            bm25_score = bm25_map.get(chunk_id, {}).get("score", 0.0)
            
            # Simple sum of scores
            combined_score = vector_score + bm25_score
            
            # Use the result with more complete information
            if chunk_id in vector_map:
                result = vector_map[chunk_id].copy()
            else:
                result = bm25_map[chunk_id].copy()
            
            result["score"] = combined_score
            result["vector_score"] = vector_score
            result["bm25_score"] = bm25_score
            
            fused_results.append(result)
        
        # Sort by combined score
        fused_results.sort(key=lambda x: x["score"], reverse=True)
        
        return fused_results
    
    def get_indexer_type(self) -> str:
        """Get the type of indexer."""
        return "hybrid"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported indexing features."""
        return [
            "hybrid_search",
            "vector_similarity_search",
            "bm25_text_search",
            "weighted_fusion",
            "reciprocal_rank_fusion",
            "comb_sum_fusion",
            "metadata_filtering",
            "batch_indexing"
        ]

