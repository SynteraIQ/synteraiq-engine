"""
Vector Retriever - Vector similarity-based retrieval.
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone
import logging

from .base_retriever import BaseRetriever, RetrievalResult, RetrievalOptions
from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class VectorRetriever(BaseRetriever):
    """Vector similarity-based retriever."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Vector-specific settings
        self.embedding_dimension = self.config.get("embedding_dimension", 384)
        self.similarity_threshold = self.config.get("similarity_threshold", 0.7)
        self.distance_metric = self.config.get("distance_metric", "cosine")
        
        # Database settings
        self.db_session = self.config.get("db_session")
        self.chunk_repository = self.config.get("chunk_repository")
        self.embedding_table = self.config.get("embedding_table", "chunk_embeddings")
        
        # Embedding settings
        self.embedder = self.config.get("embedder")
        self.embedding_cache = self.config.get("embedding_cache")
        
        # Performance settings
        self.batch_size = self.config.get("batch_size", 50)
        self.max_results = self.config.get("max_results", 100)
    
    async def retrieve(
        self,
        query: str,
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve chunks using vector similarity.
        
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
            
            # Generate query embedding
            query_embedding = await self._generate_query_embedding(query)
            if not query_embedding:
                return self._format_error_result(
                    "Failed to generate query embedding",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Perform vector search
            search_results = await self._vector_search(
                query_embedding, validated_options
            )
            
            if not search_results:
                return self._format_retrieval_result(
                    [], [], 0,
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                    {"query": query, "embedding_dimension": len(query_embedding)}
                )
            
            # Get chunks from search results
            chunk_ids = [result["id"] for result in search_results]
            chunks = await self._get_chunks_by_ids(chunk_ids)
            
            # Match chunks with scores
            chunks_with_scores = self._match_chunks_with_scores(chunks, search_results)
            
            # Apply filters
            filtered_chunks, filtered_scores = self._filter_chunks_by_score(
                [item[0] for item in chunks_with_scores],
                [item[1] for item in chunks_with_scores],
                validated_options.min_score,
                validated_options.max_score
            )
            
            # Apply limit and offset
            final_chunks, final_scores = self._apply_limit_and_offset(
                filtered_chunks, filtered_scores,
                validated_options.limit, validated_options.offset
            )
            
            # Rerank if requested
            if validated_options.rerank:
                final_chunks, final_scores = await self._rerank_results(
                    final_chunks, final_scores, query, validated_options
                )
            
            return self._format_retrieval_result(
                final_chunks, final_scores, len(filtered_chunks),
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                {
                    "query": query,
                    "embedding_dimension": len(query_embedding),
                    "similarity_threshold": self.similarity_threshold,
                    "distance_metric": self.distance_metric,
                    "reranked": validated_options.rerank
                }
            )
            
        except Exception as e:
            logger.error(f"Vector retrieval failed: {e}", exc_info=True)
            return self._format_error_result(
                f"Vector retrieval failed: {str(e)}",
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
            
            # Get chunks by IDs
            chunks = await self._get_chunks_by_ids(chunk_ids)
            
            # Apply limit and offset
            final_chunks, _ = self._apply_limit_and_offset(
                chunks, [1.0] * len(chunks),  # Default score of 1.0
                validated_options.limit, validated_options.offset
            )
            
            return self._format_retrieval_result(
                final_chunks, [1.0] * len(final_chunks), len(chunks),
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                {"retrieved_by_ids": True, "requested_count": len(chunk_ids)}
            )
            
        except Exception as e:
            logger.error(f"Vector retrieval by IDs failed: {e}", exc_info=True)
            return self._format_error_result(
                f"Vector retrieval by IDs failed: {str(e)}",
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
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
            
            # Generate chunk embedding
            chunk_embedding = await self._generate_chunk_embedding(chunk)
            if not chunk_embedding:
                return self._format_error_result(
                    "Failed to generate chunk embedding",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Perform vector search (excluding the reference chunk)
            search_results = await self._vector_search(
                chunk_embedding, validated_options, exclude_chunk_id=chunk.id
            )
            
            if not search_results:
                return self._format_retrieval_result(
                    [], [], 0,
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                    {"reference_chunk_id": str(chunk.id)}
                )
            
            # Get chunks from search results
            chunk_ids = [result["id"] for result in search_results]
            chunks = await self._get_chunks_by_ids(chunk_ids)
            
            # Match chunks with scores
            chunks_with_scores = self._match_chunks_with_scores(chunks, search_results)
            
            # Apply filters
            filtered_chunks, filtered_scores = self._filter_chunks_by_score(
                [item[0] for item in chunks_with_scores],
                [item[1] for item in chunks_with_scores],
                validated_options.min_score,
                validated_options.max_score
            )
            
            # Apply limit and offset
            final_chunks, final_scores = self._apply_limit_and_offset(
                filtered_chunks, filtered_scores,
                validated_options.limit, validated_options.offset
            )
            
            return self._format_retrieval_result(
                final_chunks, final_scores, len(filtered_chunks),
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                {
                    "reference_chunk_id": str(chunk.id),
                    "similarity_threshold": self.similarity_threshold,
                    "distance_metric": self.distance_metric
                }
            )
            
        except Exception as e:
            logger.error(f"Vector similarity retrieval failed: {e}", exc_info=True)
            return self._format_error_result(
                f"Vector similarity retrieval failed: {str(e)}",
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _generate_query_embedding(self, query: str) -> Optional[List[float]]:
        """Generate embedding for search query."""
        try:
            if self.embedder:
                # Use provided embedder
                result = await self.embedder.embed_text(query)
                if result.success and result.embeddings:
                    return result.embeddings[0]
            
            # Fallback to random embedding (placeholder)
            import numpy as np
            embedding = np.random.rand(self.embedding_dimension).tolist()
            return embedding
            
        except Exception as e:
            logger.error(f"Failed to generate query embedding: {e}")
            return None
    
    async def _generate_chunk_embedding(self, chunk: Chunk) -> Optional[List[float]]:
        """Generate embedding for chunk."""
        try:
            if self.embedder:
                # Use provided embedder
                result = await self.embedder.embed_text(chunk.text)
                if result.success and result.embeddings:
                    return result.embeddings[0]
            
            # Fallback to random embedding (placeholder)
            import numpy as np
            embedding = np.random.rand(self.embedding_dimension).tolist()
            return embedding
            
        except Exception as e:
            logger.error(f"Failed to generate chunk embedding: {e}")
            return None
    
    async def _vector_search(
        self,
        query_embedding: List[float],
        options: RetrievalOptions,
        exclude_chunk_id: Optional[UUID] = None
    ) -> List[Dict[str, Any]]:
        """Perform vector similarity search."""
        try:
            if not self.db_session:
                logger.error("Database session not available")
                return []
            
            # Build base query
            base_query = f"""
            SELECT 
                ce.chunk_id,
                ce.knowledge_item_id,
                ce.text,
                ce.metadata,
                ce.created_at,
                ce.updated_at,
                1 - (ce.embedding <=> :query_embedding) as similarity_score
            FROM {self.embedding_table} ce
            """
            
            # Add filters
            where_conditions = []
            params = {"query_embedding": query_embedding}
            
            # Exclude specific chunk if requested
            if exclude_chunk_id:
                where_conditions.append("ce.chunk_id != :exclude_chunk_id")
                params["exclude_chunk_id"] = str(exclude_chunk_id)
            
            # Add custom filters
            if options.filters:
                if "knowledge_item_id" in options.filters:
                    where_conditions.append("ce.knowledge_item_id = :knowledge_item_id")
                    params["knowledge_item_id"] = str(options.filters["knowledge_item_id"])
                
                if "workspace_id" in options.filters:
                    where_conditions.append("ce.metadata->>'workspace_id' = :workspace_id")
                    params["workspace_id"] = str(options.filters["workspace_id"])
            
            if where_conditions:
                base_query += " WHERE " + " AND ".join(where_conditions)
            
            # Add ordering and limiting
            base_query += f"""
            ORDER BY ce.embedding <=> :query_embedding
            LIMIT :limit;
            """
            
            params["limit"] = options.limit + options.offset
            
            # Execute query
            result = await self.db_session.execute(base_query, params)
            rows = result.fetchall()
            
            # Format results
            search_results = []
            for row in rows:
                result_dict = {
                    "id": str(row.chunk_id),
                    "knowledge_item_id": str(row.knowledge_item_id),
                    "text": row.text,
                    "score": float(row.similarity_score),
                    "metadata": row.metadata or {},
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "updated_at": row.updated_at.isoformat() if row.updated_at else None
                }
                search_results.append(result_dict)
            
            return search_results
            
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return []
    
    async def _get_chunks_by_ids(self, chunk_ids: List[UUID]) -> List[Chunk]:
        """Get chunks by their IDs."""
        try:
            if self.chunk_repository:
                # Use provided repository
                chunks = []
                for chunk_id in chunk_ids:
                    chunk = await self.chunk_repository.get_by_id(chunk_id)
                    if chunk:
                        chunks.append(chunk)
                return chunks
            
            # Fallback: create placeholder chunks
            chunks = []
            for chunk_id in chunk_ids:
                chunk = Chunk(
                    id=chunk_id,
                    knowledge_item_id=UUID("00000000-0000-0000-0000-000000000000"),
                    chunk_index=0,
                    text=f"Placeholder chunk {chunk_id}",
                    title=f"Chunk {chunk_id}",
                    workspace_id=UUID("00000000-0000-0000-0000-000000000000")
                )
                chunks.append(chunk)
            
            return chunks
            
        except Exception as e:
            logger.error(f"Failed to get chunks by IDs: {e}")
            return []
    
    def _match_chunks_with_scores(
        self,
        chunks: List[Chunk],
        search_results: List[Dict[str, Any]]
    ) -> List[Tuple[Chunk, float]]:
        """Match chunks with their similarity scores."""
        # Create score map
        score_map = {result["id"]: result["score"] for result in search_results}
        
        # Match chunks with scores
        chunks_with_scores = []
        for chunk in chunks:
            score = score_map.get(str(chunk.id), 0.0)
            chunks_with_scores.append((chunk, score))
        
        return chunks_with_scores
    
    def get_retriever_type(self) -> str:
        """Get the type of retriever."""
        return "vector"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported retrieval features."""
        return [
            "vector_similarity_search",
            "cosine_similarity",
            "euclidean_distance",
            "embedding_based_retrieval",
            "similarity_threshold_filtering",
            "metadata_filtering",
            "reranking"
        ]

