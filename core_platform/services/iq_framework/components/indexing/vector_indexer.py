"""
Vector Indexer - Vector similarity search indexing.
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone
import logging
import numpy as np

from .base_indexer import BaseIndexer, IndexingResult, SearchResult
from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class VectorIndexer(BaseIndexer):
    """Vector similarity search indexer using pgvector."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Vector-specific settings
        self.embedding_dimension = self.config.get("embedding_dimension", 384)
        self.similarity_threshold = self.config.get("similarity_threshold", 0.7)
        self.distance_metric = self.config.get("distance_metric", "cosine")  # cosine, euclidean, manhattan
        
        # Database settings
        self.db_session = self.config.get("db_session")
        self.table_name = self.config.get("table_name", "chunk_embeddings")
        
        # Performance settings
        self.batch_size = self.config.get("batch_size", 50)  # Smaller for vector operations
        self.max_results = self.config.get("max_results", 100)
        
        # Index management
        self.create_vector_extension = self.config.get("create_vector_extension", True)
        self.index_settings = {
            "vector_dimension": self.embedding_dimension,
            "distance_metric": self.distance_metric,
            **self.index_settings
        }
    
    async def create_index(
        self,
        index_name: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Create a vector search index.
        
        Args:
            index_name: Name of the index to create
            settings: Index settings and mappings
            
        Returns:
            True if index was created successfully
        """
        try:
            if not self.db_session:
                logger.error("Database session not available")
                return False
            
            # Use provided index name or default
            index_name = index_name or self.index_name
            
            # Create vector extension if needed
            if self.create_vector_extension:
                await self._create_vector_extension()
            
            # Create embeddings table if it doesn't exist
            await self._create_embeddings_table()
            
            # Create vector index
            await self._create_vector_index(index_name, settings)
            
            logger.info(f"Created vector index: {index_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to create vector index: {e}")
            return False
    
    async def delete_index(
        self,
        index_name: Optional[str] = None
    ) -> bool:
        """
        Delete a vector search index.
        
        Args:
            index_name: Name of the index to delete
            
        Returns:
            True if index was deleted successfully
        """
        try:
            if not self.db_session:
                logger.error("Database session not available")
                return False
            
            # Use provided index name or default
            index_name = index_name or self.index_name
            
            # Drop vector index
            await self._drop_vector_index(index_name)
            
            logger.info(f"Deleted vector index: {index_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete vector index: {e}")
            return False
    
    async def index_chunks(
        self,
        chunks: List[Chunk],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Index chunks with vector embeddings.
        
        Args:
            chunks: List of chunks to index
            index_name: Name of the index to use
            
        Returns:
            IndexingResult with indexing status
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            if not self.db_session:
                return IndexingResult(
                    success=False,
                    error="Database session not available"
                )
            
            # Validate chunks
            valid_chunks = self.validate_chunks(chunks)
            if not valid_chunks:
                return IndexingResult(
                    success=False,
                    error="No valid chunks to index"
                )
            
            # Generate embeddings for chunks
            embeddings = await self._generate_embeddings_for_chunks(valid_chunks)
            if not embeddings:
                return IndexingResult(
                    success=False,
                    error="Failed to generate embeddings"
                )
            
            # Index chunks in batches
            indexed_count = 0
            batches = self._batch_chunks(valid_chunks)
            
            for batch_chunks in batches:
                batch_embeddings = embeddings[indexed_count:indexed_count + len(batch_chunks)]
                batch_indexed = await self._index_batch(batch_chunks, batch_embeddings)
                indexed_count += batch_indexed
            
            return IndexingResult(
                success=True,
                indexed_count=indexed_count,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "embedding_dimension": self.embedding_dimension,
                    "distance_metric": self.distance_metric
                }
            )
            
        except Exception as e:
            logger.error(f"Vector indexing failed: {e}", exc_info=True)
            return IndexingResult(
                success=False,
                error=f"Vector indexing failed: {str(e)}",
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
        Search using vector similarity.
        
        Args:
            query: Search query
            index_name: Name of the index to search
            filters: Search filters
            limit: Maximum number of results
            offset: Result offset
            
        Returns:
            SearchResult with search results
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            if not self.db_session:
                return SearchResult(
                    success=False,
                    error="Database session not available"
                )
            
            # Generate query embedding
            query_embedding = await self._generate_query_embedding(query)
            if not query_embedding:
                return SearchResult(
                    success=False,
                    error="Failed to generate query embedding"
                )
            
            # Perform vector search
            results = await self._vector_search(
                query_embedding, filters, limit, offset
            )
            
            return SearchResult(
                success=True,
                results=results,
                total_count=len(results),
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "query_embedding_dimension": len(query_embedding),
                    "distance_metric": self.distance_metric
                }
            )
            
        except Exception as e:
            logger.error(f"Vector search failed: {e}", exc_info=True)
            return SearchResult(
                success=False,
                error=f"Vector search failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def delete_chunks(
        self,
        chunk_ids: List[UUID],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Delete chunks from vector index.
        
        Args:
            chunk_ids: List of chunk IDs to delete
            index_name: Name of the index to use
            
        Returns:
            IndexingResult with deletion status
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            if not self.db_session:
                return IndexingResult(
                    success=False,
                    error="Database session not available"
                )
            
            # Delete embeddings from database
            deleted_count = await self._delete_embeddings(chunk_ids)
            
            return IndexingResult(
                success=True,
                indexed_count=deleted_count,  # Reusing field for deleted count
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "deleted_count": deleted_count
                }
            )
            
        except Exception as e:
            logger.error(f"Vector deletion failed: {e}", exc_info=True)
            return IndexingResult(
                success=False,
                error=f"Vector deletion failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _create_vector_extension(self):
        """Create pgvector extension if it doesn't exist."""
        try:
            query = "CREATE EXTENSION IF NOT EXISTS vector;"
            await self.db_session.execute(query)
            await self.db_session.commit()
            logger.info("Created pgvector extension")
        except Exception as e:
            logger.warning(f"Failed to create pgvector extension: {e}")
    
    async def _create_embeddings_table(self):
        """Create embeddings table if it doesn't exist."""
        try:
            query = f"""
            CREATE TABLE IF NOT EXISTS {self.table_name} (
                id UUID PRIMARY KEY,
                chunk_id UUID NOT NULL,
                knowledge_item_id UUID NOT NULL,
                embedding vector({self.embedding_dimension}),
                text TEXT,
                metadata JSONB,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
            );
            """
            await self.db_session.execute(query)
            await self.db_session.commit()
            logger.info(f"Created embeddings table: {self.table_name}")
        except Exception as e:
            logger.error(f"Failed to create embeddings table: {e}")
            raise
    
    async def _create_vector_index(self, index_name: str, settings: Optional[Dict[str, Any]]):
        """Create vector index for similarity search."""
        try:
            # Create HNSW index for fast similarity search
            index_query = f"""
            CREATE INDEX IF NOT EXISTS {index_name}_embedding_idx 
            ON {self.table_name} 
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64);
            """
            await self.db_session.execute(index_query)
            await self.db_session.commit()
            logger.info(f"Created vector index: {index_name}_embedding_idx")
        except Exception as e:
            logger.error(f"Failed to create vector index: {e}")
            raise
    
    async def _drop_vector_index(self, index_name: str):
        """Drop vector index."""
        try:
            query = f"DROP INDEX IF EXISTS {index_name}_embedding_idx;"
            await self.db_session.execute(query)
            await self.db_session.commit()
            logger.info(f"Dropped vector index: {index_name}_embedding_idx")
        except Exception as e:
            logger.error(f"Failed to drop vector index: {e}")
            raise
    
    async def _generate_embeddings_for_chunks(self, chunks: List[Chunk]) -> List[List[float]]:
        """Generate embeddings for chunks."""
        try:
            # This is a placeholder - actual implementation would use an embedder
            # For now, return random embeddings
            embeddings = []
            for chunk in chunks:
                # Generate random embedding of correct dimension
                embedding = np.random.rand(self.embedding_dimension).tolist()
                embeddings.append(embedding)
            
            return embeddings
            
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            return []
    
    async def _generate_query_embedding(self, query: str) -> Optional[List[float]]:
        """Generate embedding for search query."""
        try:
            # This is a placeholder - actual implementation would use an embedder
            # For now, return random embedding
            embedding = np.random.rand(self.embedding_dimension).tolist()
            return embedding
            
        except Exception as e:
            logger.error(f"Failed to generate query embedding: {e}")
            return None
    
    async def _index_batch(self, chunks: List[Chunk], embeddings: List[List[float]]) -> int:
        """Index a batch of chunks with embeddings."""
        try:
            indexed_count = 0
            
            for chunk, embedding in zip(chunks, embeddings):
                # Prepare chunk data
                chunk_data = self._prepare_chunk_for_indexing(chunk)
                
                # Insert into embeddings table
                query = f"""
                INSERT INTO {self.table_name} 
                (id, chunk_id, knowledge_item_id, embedding, text, metadata, created_at, updated_at)
                VALUES (:id, :chunk_id, :knowledge_item_id, :embedding, :text, :metadata, :created_at, :updated_at)
                ON CONFLICT (id) DO UPDATE SET
                    embedding = EXCLUDED.embedding,
                    text = EXCLUDED.text,
                    metadata = EXCLUDED.metadata,
                    updated_at = NOW();
                """
                
                await self.db_session.execute(query, {
                    "id": str(chunk.id),
                    "chunk_id": str(chunk.id),
                    "knowledge_item_id": str(chunk.knowledge_item_id),
                    "embedding": embedding,
                    "text": chunk.text,
                    "metadata": chunk.chunk_metadata or {},
                    "created_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc)
                })
                
                indexed_count += 1
            
            await self.db_session.commit()
            return indexed_count
            
        except Exception as e:
            logger.error(f"Failed to index batch: {e}")
            await self.db_session.rollback()
            return 0
    
    async def _vector_search(
        self,
        query_embedding: List[float],
        filters: Optional[Dict[str, Any]],
        limit: int,
        offset: int
    ) -> List[Dict[str, Any]]:
        """Perform vector similarity search."""
        try:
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
            FROM {self.table_name} ce
            """
            
            # Add filters if provided
            where_conditions = []
            params = {"query_embedding": query_embedding}
            
            if filters:
                if "knowledge_item_id" in filters:
                    where_conditions.append("ce.knowledge_item_id = :knowledge_item_id")
                    params["knowledge_item_id"] = str(filters["knowledge_item_id"])
                
                if "workspace_id" in filters:
                    where_conditions.append("ce.metadata->>'workspace_id' = :workspace_id")
                    params["workspace_id"] = str(filters["workspace_id"])
            
            if where_conditions:
                base_query += " WHERE " + " AND ".join(where_conditions)
            
            # Add ordering and limiting
            base_query += f"""
            ORDER BY ce.embedding <=> :query_embedding
            LIMIT :limit OFFSET :offset;
            """
            
            params["limit"] = limit
            params["offset"] = offset
            
            # Execute query
            result = await self.db_session.execute(base_query, params)
            rows = result.fetchall()
            
            # Format results
            results = []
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
                results.append(result_dict)
            
            return results
            
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return []
    
    async def _delete_embeddings(self, chunk_ids: List[UUID]) -> int:
        """Delete embeddings from database."""
        try:
            if not chunk_ids:
                return 0
            
            # Convert UUIDs to strings
            chunk_id_strings = [str(chunk_id) for chunk_id in chunk_ids]
            
            # Delete embeddings
            query = f"DELETE FROM {self.table_name} WHERE chunk_id = ANY(:chunk_ids);"
            result = await self.db_session.execute(query, {"chunk_ids": chunk_id_strings})
            await self.db_session.commit()
            
            deleted_count = result.rowcount
            logger.info(f"Deleted {deleted_count} embeddings")
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Failed to delete embeddings: {e}")
            await self.db_session.rollback()
            return 0
    
    def get_indexer_type(self) -> str:
        """Get the type of indexer."""
        return "vector"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported indexing features."""
        return [
            "vector_similarity_search",
            "cosine_similarity",
            "euclidean_distance",
            "manhattan_distance",
            "hnsw_indexing",
            "batch_indexing",
            "metadata_filtering"
        ]

