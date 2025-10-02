"""
BM25 Retriever - BM25 text-based retrieval.
"""

from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone
import logging

from .base_retriever import BaseRetriever, RetrievalResult, RetrievalOptions
from core_platform.entities.knowledge.chunk import Chunk

logger = logging.getLogger(__name__)

class BM25Retriever(BaseRetriever):
    """BM25 text-based retriever."""
    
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
        self.chunk_repository = self.config.get("chunk_repository")
        self.text_index_table = self.config.get("text_index_table", "chunk_text_index")
        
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
    
    async def retrieve(
        self,
        query: str,
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve chunks using BM25 text search.
        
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
            
            # Process query
            processed_query = self._process_text(query)
            if not processed_query:
                return self._format_error_result(
                    "Empty query after processing",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Perform BM25 search
            search_results = await self._bm25_search(processed_query, validated_options)
            
            if not search_results:
                return self._format_retrieval_result(
                    [], [], 0,
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                    {"query": query, "processed_query": processed_query}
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
                    "processed_query": processed_query,
                    "k1": self.k1,
                    "b": self.b,
                    "reranked": validated_options.rerank
                }
            )
            
        except Exception as e:
            logger.error(f"BM25 retrieval failed: {e}", exc_info=True)
            return self._format_error_result(
                f"BM25 retrieval failed: {str(e)}",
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
            logger.error(f"BM25 retrieval by IDs failed: {e}", exc_info=True)
            return self._format_error_result(
                f"BM25 retrieval by IDs failed: {str(e)}",
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def retrieve_similar(
        self,
        chunk: Chunk,
        options: Optional[RetrievalOptions] = None
    ) -> RetrievalResult:
        """
        Retrieve chunks similar to a given chunk using text similarity.
        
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
            
            # Process chunk text as query
            processed_query = self._process_text(chunk.text)
            if not processed_query:
                return self._format_error_result(
                    "Empty chunk text after processing",
                    (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Perform BM25 search (excluding the reference chunk)
            search_results = await self._bm25_search(
                processed_query, validated_options, exclude_chunk_id=chunk.id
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
                    "k1": self.k1,
                    "b": self.b
                }
            )
            
        except Exception as e:
            logger.error(f"BM25 similarity retrieval failed: {e}", exc_info=True)
            return self._format_error_result(
                f"BM25 similarity retrieval failed: {str(e)}",
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    def _process_text(self, text: str) -> str:
        """Process text for indexing and searching."""
        if not text:
            return ""
        
        # Convert to lowercase
        text = text.lower()
        
        # Remove special characters and keep only alphanumeric and spaces
        import re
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
    
    async def _bm25_search(
        self,
        processed_query: str,
        options: RetrievalOptions,
        exclude_chunk_id: Optional[UUID] = None
    ) -> List[Dict[str, Any]]:
        """Perform BM25 text search."""
        try:
            if not self.db_session:
                logger.error("Database session not available")
                return []
            
            # Build base query using PostgreSQL full-text search
            base_query = f"""
            SELECT 
                cti.chunk_id,
                cti.knowledge_item_id,
                cti.text,
                cti.metadata,
                cti.created_at,
                cti.updated_at,
                ts_rank(to_tsvector('english', cti.processed_text), plainto_tsquery('english', :query)) as bm25_score
            FROM {self.text_index_table} cti
            WHERE to_tsvector('english', cti.processed_text) @@ plainto_tsquery('english', :query)
            """
            
            # Add filters
            params = {"query": processed_query}
            
            # Exclude specific chunk if requested
            if exclude_chunk_id:
                base_query += " AND cti.chunk_id != :exclude_chunk_id"
                params["exclude_chunk_id"] = str(exclude_chunk_id)
            
            # Add custom filters
            if options.filters:
                if "knowledge_item_id" in options.filters:
                    base_query += " AND cti.knowledge_item_id = :knowledge_item_id"
                    params["knowledge_item_id"] = str(options.filters["knowledge_item_id"])
                
                if "workspace_id" in options.filters:
                    base_query += " AND cti.metadata->>'workspace_id' = :workspace_id"
                    params["workspace_id"] = str(options.filters["workspace_id"])
            
            # Add ordering and limiting
            base_query += f"""
            ORDER BY bm25_score DESC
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
                    "score": float(row.bm25_score),
                    "metadata": row.metadata or {},
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "updated_at": row.updated_at.isoformat() if row.updated_at else None
                }
                search_results.append(result_dict)
            
            return search_results
            
        except Exception as e:
            logger.error(f"BM25 search failed: {e}")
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
        """Match chunks with their BM25 scores."""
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
        return "bm25"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported retrieval features."""
        features = [
            "text_search",
            "bm25_ranking",
            "full_text_search",
            "stopword_removal",
            "term_filtering",
            "keyword_search",
            "metadata_filtering",
            "reranking"
        ]
        
        if self.stem_terms:
            features.append("term_stemming")
        
        return features
