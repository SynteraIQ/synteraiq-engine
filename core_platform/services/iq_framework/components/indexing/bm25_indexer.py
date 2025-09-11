"""
BM25 Indexer - BM25 text search indexing.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone
import logging
import re

from .base_indexer import BaseIndexer, IndexingResult, SearchResult
from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class BM25Indexer(BaseIndexer):
    """BM25 text search indexer."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # BM25-specific settings
        self.k1 = self.config.get("k1", 1.2)  # Term frequency saturation parameter
        self.b = self.config.get("b", 0.75)   # Length normalization parameter
        
        # Text processing settings
        self.min_term_length = self.config.get("min_term_length", 2)
        self.max_term_length = self.config.get("max_term_length", 50)
        self.remove_stopwords = self.config.get("remove_stopwords", True)
        self.stem_terms = self.config.get("stem_terms", False)
        
        # Database settings
        self.db_session = self.config.get("db_session")
        self.table_name = self.config.get("table_name", "chunk_text_index")
        
        # Performance settings
        self.batch_size = self.config.get("batch_size", 100)
        self.max_results = self.config.get("max_results", 100)
        
        # Initialize stopwords
        self.stopwords = self._load_stopwords() if self.remove_stopwords else set()
    
    def _load_stopwords(self) -> set:
        """Load stopwords for text processing."""
        # Basic English stopwords
        return {
            "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
            "has", "he", "in", "is", "it", "its", "of", "on", "that", "the",
            "to", "was", "will", "with", "would", "you", "your", "this",
            "these", "they", "them", "their", "there", "then", "than",
            "but", "or", "so", "if", "when", "where", "why", "how", "what",
            "who", "which", "can", "could", "should", "would", "may", "might"
        }
    
    async def create_index(
        self,
        index_name: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Create a BM25 text search index.
        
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
            
            # Create text index table if it doesn't exist
            await self._create_text_index_table()
            
            # Create text search index
            await self._create_text_search_index(index_name, settings)
            
            logger.info(f"Created BM25 index: {index_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to create BM25 index: {e}")
            return False
    
    async def delete_index(
        self,
        index_name: Optional[str] = None
    ) -> bool:
        """
        Delete a BM25 text search index.
        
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
            
            # Drop text search index
            await self._drop_text_search_index(index_name)
            
            logger.info(f"Deleted BM25 index: {index_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete BM25 index: {e}")
            return False
    
    async def index_chunks(
        self,
        chunks: List[Chunk],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Index chunks with BM25 text search.
        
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
            
            # Index chunks in batches
            indexed_count = 0
            batches = self._batch_chunks(valid_chunks)
            
            for batch_chunks in batches:
                batch_indexed = await self._index_batch(batch_chunks)
                indexed_count += batch_indexed
            
            return IndexingResult(
                success=True,
                indexed_count=indexed_count,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "k1": self.k1,
                    "b": self.b,
                    "remove_stopwords": self.remove_stopwords,
                    "stem_terms": self.stem_terms
                }
            )
            
        except Exception as e:
            logger.error(f"BM25 indexing failed: {e}", exc_info=True)
            return IndexingResult(
                success=False,
                error=f"BM25 indexing failed: {str(e)}",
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
        Search using BM25 text search.
        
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
            
            # Process query
            processed_query = self._process_text(query)
            if not processed_query:
                return SearchResult(
                    success=False,
                    error="Empty query after processing"
                )
            
            # Perform BM25 search
            results = await self._bm25_search(
                processed_query, filters, limit, offset
            )
            
            return SearchResult(
                success=True,
                results=results,
                total_count=len(results),
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "index_name": index_name or self.index_name,
                    "processed_query": processed_query,
                    "k1": self.k1,
                    "b": self.b
                }
            )
            
        except Exception as e:
            logger.error(f"BM25 search failed: {e}", exc_info=True)
            return SearchResult(
                success=False,
                error=f"BM25 search failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def delete_chunks(
        self,
        chunk_ids: List[UUID],
        index_name: Optional[str] = None
    ) -> IndexingResult:
        """
        Delete chunks from BM25 index.
        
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
            
            # Delete from text index
            deleted_count = await self._delete_text_index(chunk_ids)
            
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
            logger.error(f"BM25 deletion failed: {e}", exc_info=True)
            return IndexingResult(
                success=False,
                error=f"BM25 deletion failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _create_text_index_table(self):
        """Create text index table if it doesn't exist."""
        try:
            from sqlalchemy import text
            query = text(f"""
            CREATE TABLE IF NOT EXISTS {self.table_name} (
                id UUID PRIMARY KEY,
                chunk_id UUID NOT NULL,
                knowledge_item_id UUID NOT NULL,
                text TEXT NOT NULL,
                processed_text TEXT,
                term_frequencies JSONB,
                document_length INTEGER,
                metadata JSONB,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
            );
            """)
            await self.db_session.execute(query)
            await self.db_session.commit()
            logger.info(f"Created text index table: {self.table_name}")
        except Exception as e:
            logger.error(f"Failed to create text index table: {e}")
            raise
    
    async def _create_text_search_index(self, index_name: str, settings: Optional[Dict[str, Any]]):
        """Create text search index."""
        try:
            # Create GIN index for full-text search
            from sqlalchemy import text
            index_query = text(f"""
            CREATE INDEX IF NOT EXISTS {index_name}_text_idx 
            ON {self.table_name} 
            USING gin(to_tsvector('english', processed_text));
            """)
            await self.db_session.execute(index_query)
            await self.db_session.commit()
            logger.info(f"Created text search index: {index_name}_text_idx")
        except Exception as e:
            logger.error(f"Failed to create text search index: {e}")
            raise
    
    async def _drop_text_search_index(self, index_name: str):
        """Drop text search index."""
        try:
            from sqlalchemy import text
            query = text(f"DROP INDEX IF EXISTS {index_name}_text_idx;")
            await self.db_session.execute(query)
            await self.db_session.commit()
            logger.info(f"Dropped text search index: {index_name}_text_idx")
        except Exception as e:
            logger.error(f"Failed to drop text search index: {e}")
            raise
    
    def _process_text(self, text: str) -> str:
        """Process text for indexing and searching."""
        if not text:
            return ""
        
        # Convert to lowercase
        text = text.lower()
        
        # Remove special characters and keep only alphanumeric and spaces
        text = re.sub(r'[^a-z0-9\s]', ' ', text)
        
        # Split into terms
        terms = text.split()
        
        # Filter terms
        filtered_terms = []
        for term in terms:
            # Check length
            if len(term) < self.min_term_length or len(term) > self.max_term_length:
                continue
            
            # Remove stopwords
            if self.remove_stopwords and term in self.stopwords:
                continue
            
            # Stem terms if enabled
            if self.stem_terms:
                term = self._stem_term(term)
            
            filtered_terms.append(term)
        
        return " ".join(filtered_terms)
    
    def _stem_term(self, term: str) -> str:
        """Simple stemming (placeholder - would use proper stemming library)."""
        # Simple suffix removal
        suffixes = ["ing", "ed", "er", "est", "ly", "tion", "sion", "ness", "ment"]
        for suffix in suffixes:
            if term.endswith(suffix) and len(term) > len(suffix) + 2:
                return term[:-len(suffix)]
        return term
    
    def _calculate_term_frequencies(self, text: str) -> Dict[str, int]:
        """Calculate term frequencies for text."""
        processed_text = self._process_text(text)
        terms = processed_text.split()
        
        term_frequencies = {}
        for term in terms:
            term_frequencies[term] = term_frequencies.get(term, 0) + 1
        
        return term_frequencies
    
    async def _index_batch(self, chunks: List[Chunk]) -> int:
        """Index a batch of chunks."""
        try:
            indexed_count = 0
            
            for chunk in chunks:
                # Process text
                processed_text = self._process_text(chunk.text)
                term_frequencies = self._calculate_term_frequencies(chunk.text)
                document_length = len(processed_text.split())
                
                # Insert into text index table
                from sqlalchemy import text
                query = text(f"""
                INSERT INTO {self.table_name} 
                (id, chunk_id, knowledge_item_id, text, processed_text, term_frequencies, document_length, metadata, created_at, updated_at)
                VALUES (:id, :chunk_id, :knowledge_item_id, :text, :processed_text, :term_frequencies, :document_length, :metadata, :created_at, :updated_at)
                ON CONFLICT (id) DO UPDATE SET
                    text = EXCLUDED.text,
                    processed_text = EXCLUDED.processed_text,
                    term_frequencies = EXCLUDED.term_frequencies,
                    document_length = EXCLUDED.document_length,
                    metadata = EXCLUDED.metadata,
                    updated_at = NOW();
                """)
                
                await self.db_session.execute(query, {
                    "id": str(chunk.id),
                    "chunk_id": str(chunk.id),
                    "knowledge_item_id": str(chunk.knowledge_item_id),
                    "text": chunk.text,
                    "processed_text": processed_text,
                    "term_frequencies": term_frequencies,
                    "document_length": document_length,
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
    
    async def _bm25_search(
        self,
        processed_query: str,
        filters: Optional[Dict[str, Any]],
        limit: int,
        offset: int
    ) -> List[Dict[str, Any]]:
        """Perform BM25 text search."""
        try:
            # Build base query using PostgreSQL full-text search
            from sqlalchemy import text
            base_query = text(f"""
            SELECT 
                cti.chunk_id,
                cti.knowledge_item_id,
                cti.text,
                cti.metadata,
                cti.created_at,
                cti.updated_at,
                ts_rank(to_tsvector('english', cti.processed_text), plainto_tsquery('english', :query)) as bm25_score
            FROM {self.table_name} cti
            WHERE to_tsvector('english', cti.processed_text) @@ plainto_tsquery('english', :query)
            """)
            
            # Add filters if provided
            params = {"query": processed_query}
            query_str = str(base_query)
            
            if filters:
                if "knowledge_item_id" in filters:
                    query_str += " AND cti.knowledge_item_id = :knowledge_item_id"
                    params["knowledge_item_id"] = str(filters["knowledge_item_id"])
                
                if "workspace_id" in filters:
                    query_str += " AND cti.metadata->>'workspace_id' = :workspace_id"
                    params["workspace_id"] = str(filters["workspace_id"])
            
            # Add ordering and limiting
            query_str += f"""
            ORDER BY bm25_score DESC
            LIMIT :limit OFFSET :offset;
            """
            
            params["limit"] = limit
            params["offset"] = offset
            
            # Create final query
            final_query = text(query_str)
            
            # Execute query
            result = await self.db_session.execute(final_query, params)
            rows = result.fetchall()
            
            # Format results
            results = []
            for row in rows:
                result_dict = {
                    "id": str(row.chunk_id),
                    "knowledge_item_id": str(row.knowledge_item_id),
                    "text": row.text,
                    "score": float(row.bm25_score),
                    "metadata": row.metadata or {},
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "updated_at": row.updated_at.isoformat() if row.updated_at else None
                }
                results.append(result_dict)
            
            return results
            
        except Exception as e:
            logger.error(f"BM25 search failed: {e}")
            return []
    
    async def _delete_text_index(self, chunk_ids: List[UUID]) -> int:
        """Delete from text index."""
        try:
            if not chunk_ids:
                return 0
            
            # Convert UUIDs to strings
            chunk_id_strings = [str(chunk_id) for chunk_id in chunk_ids]
            
            # Delete from text index
            from sqlalchemy import text
            query = text(f"DELETE FROM {self.table_name} WHERE chunk_id = ANY(:chunk_ids);")
            result = await self.db_session.execute(query, {"chunk_ids": chunk_id_strings})
            await self.db_session.commit()
            
            deleted_count = result.rowcount
            logger.info(f"Deleted {deleted_count} text index entries")
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Failed to delete text index: {e}")
            await self.db_session.rollback()
            return 0
    
    def get_indexer_type(self) -> str:
        """Get the type of indexer."""
        return "bm25"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported indexing features."""
        features = [
            "text_search",
            "bm25_ranking",
            "full_text_search",
            "stopword_removal",
            "term_filtering"
        ]
        
        if self.stem_terms:
            features.append("term_stemming")
        
        return features

