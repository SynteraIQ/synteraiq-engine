# rag/vectorstore/providers/enhanced_chromadb_store.py
"""
Enhanced ChromaDB vector store with production features for MVP.

Features:
- Automatic persistence configuration
- Batch processing with error recovery
- Metadata filtering optimization
- Collection management
- Performance monitoring
- Hybrid search improvements
"""

from __future__ import annotations
import os
import logging
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from dataclasses import dataclass, field
import numpy as np
import hashlib
import json

from ..base_store import BaseVectorStore, VectorRecord, EmbeddingModel

logger = logging.getLogger(__name__)


@dataclass
class ChromaDBConfig:
    """Configuration for ChromaDB store"""
    collection_name: str = "capex_documents"
    persist_directory: Optional[str] = None
    batch_size: int = 100
    distance_metric: str = "cosine"  # cosine, l2, ip
    
    # Performance settings
    enable_caching: bool = True
    cache_ttl_seconds: int = 3600
    
    # Hybrid search settings
    enable_hybrid: bool = True
    bm25_weight: float = 0.3
    
    # Error recovery
    max_retries: int = 3
    retry_delay: float = 0.5
    
    # Collection settings
    auto_create_collection: bool = True
    reset_on_init: bool = False
    
    # Monitoring
    enable_metrics: bool = True
    log_slow_queries: bool = True
    slow_query_threshold: float = 1.0  # seconds


@dataclass
class VectorStoreMetrics:
    """Metrics for monitoring vector store performance"""
    total_adds: int = 0
    total_deletes: int = 0
    total_queries: int = 0
    failed_operations: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    avg_query_time: float = 0.0
    total_documents: int = 0
    collection_size_mb: float = 0.0
    last_error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert metrics to dictionary"""
        return {
            'total_adds': self.total_adds,
            'total_deletes': self.total_deletes,
            'total_queries': self.total_queries,
            'failed_operations': self.failed_operations,
            'cache_hits': self.cache_hits,
            'cache_misses': self.cache_misses,
            'avg_query_time': self.avg_query_time,
            'total_documents': self.total_documents,
            'collection_size_mb': self.collection_size_mb,
            'last_error': self.last_error
        }


class QueryCache:
    """Simple query cache for improved performance"""
    
    def __init__(self, ttl_seconds: int = 3600):
        self.cache: Dict[str, Tuple[List[Any], float]] = {}
        self.ttl = ttl_seconds
    
    def get(self, key: str) -> Optional[List[Any]]:
        """Get cached results if not expired"""
        if key in self.cache:
            results, timestamp = self.cache[key]
            if time.time() - timestamp < self.ttl:
                return results
            else:
                del self.cache[key]
        return None
    
    def set(self, key: str, results: List[Any]) -> None:
        """Cache query results"""
        self.cache[key] = (results, time.time())
    
    def clear(self) -> None:
        """Clear all cached results"""
        self.cache.clear()
    
    def make_key(self, query: str, **kwargs) -> str:
        """Create cache key from query and parameters"""
        key_data = {'query': query, **kwargs}
        key_str = json.dumps(key_data, sort_keys=True)
        return hashlib.md5(key_str.encode()).hexdigest()


class EnhancedChromaDBStore(BaseVectorStore):
    """
    Production-ready ChromaDB vector store for CapEx MVP.
    
    Features:
    - Automatic persistence with configurable directory
    - Batch processing for large document sets
    - Advanced metadata filtering
    - Query caching for performance
    - Hybrid search (dense + BM25)
    - Comprehensive error handling
    - Performance monitoring
    """
    
    def __init__(self, 
                 embedder: EmbeddingModel,
                 config: Optional[ChromaDBConfig] = None):
        """
        Initialize enhanced ChromaDB store.
        
        Args:
            embedder: Embedding model for encoding texts
            config: Store configuration
        """
        self.embedder = embedder
        self.config = config or ChromaDBConfig()
        self.metrics = VectorStoreMetrics()
        
        # Initialize cache if enabled
        self.cache = QueryCache(self.config.cache_ttl_seconds) if self.config.enable_caching else None
        
        # Initialize ChromaDB
        self._init_chromadb()
        
        logger.info(f"Initialized EnhancedChromaDBStore with collection: {self.config.collection_name}")
    
    def _init_chromadb(self):
        """Initialize ChromaDB client and collection"""
        try:
            import chromadb
            from chromadb.config import Settings
            
            # Configure persistence
            if self.config.persist_directory:
                persist_path = Path(self.config.persist_directory)
                persist_path.mkdir(parents=True, exist_ok=True)
                
                settings = Settings(
                    persist_directory=str(persist_path),
                    anonymized_telemetry=False
                )
                self._client = chromadb.PersistentClient(
                    path=str(persist_path),
                    settings=settings
                )
                logger.info(f"Using persistent ChromaDB at: {persist_path}")
            else:
                # In-memory client
                self._client = chromadb.Client()
                logger.info("Using in-memory ChromaDB")
            
            # Get or create collection
            if self.config.reset_on_init:
                try:
                    self._client.delete_collection(self.config.collection_name)
                    logger.info(f"Reset collection: {self.config.collection_name}")
                except Exception:
                    pass
            
            # Create collection with metadata
            self._collection = self._client.get_or_create_collection(
                name=self.config.collection_name,
                metadata={
                    "hnsw:space": self.config.distance_metric,
                    "created_at": time.time(),
                    "description": "CapEx document embeddings for RAG"
                }
            )
            
            self._use_chroma = True
            self.metrics.total_documents = self._collection.count()
            
        except ImportError:
            logger.error("ChromaDB not installed. Install with: pip install chromadb")
            raise RuntimeError("ChromaDB required for vector store")
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            self.metrics.last_error = str(e)
            raise
    
    def add(self, records: Iterable[VectorRecord]) -> None:
        """
        Add records to the vector store with batch processing.
        
        Args:
            records: Iterable of VectorRecord objects
        """
        records_list = list(records)
        if not records_list:
            return
        
        logger.info(f"Adding {len(records_list)} records to vector store")
        
        # Process in batches
        for i in range(0, len(records_list), self.config.batch_size):
            batch = records_list[i:i + self.config.batch_size]
            self._add_batch(batch)
        
        # Clear cache after adding new documents
        if self.cache:
            self.cache.clear()
        
        # Update metrics
        self.metrics.total_adds += len(records_list)
        self.metrics.total_documents = self._collection.count()
    
    def _add_batch(self, batch: List[VectorRecord]) -> None:
        """Add a batch of records with retry logic"""
        for attempt in range(self.config.max_retries):
            try:
                # Prepare batch data
                ids = []
                texts = []
                embeddings = []
                metadatas = []
                
                for record in batch:
                    ids.append(record.id)
                    texts.append(record.text)
                    
                    # Get or compute embedding
                    if record.embedding is not None:
                        embeddings.append(record.embedding.tolist())
                    else:
                        # Compute embedding
                        embedding = self.embedder.encode([record.text])[0]
                        embeddings.append(embedding.tolist())
                    
                    # Prepare metadata
                    metadata = record.metadata.copy()
                    # Ensure all metadata values are JSON-serializable
                    metadata = self._sanitize_metadata(metadata)
                    metadatas.append(metadata)
                
                # Add to collection
                self._collection.add(
                    ids=ids,
                    documents=texts,
                    embeddings=embeddings,
                    metadatas=metadatas
                )
                
                logger.debug(f"Successfully added batch of {len(batch)} records")
                return
                
            except Exception as e:
                logger.warning(f"Attempt {attempt + 1} failed: {e}")
                self.metrics.failed_operations += 1
                self.metrics.last_error = str(e)
                
                if attempt < self.config.max_retries - 1:
                    time.sleep(self.config.retry_delay * (2 ** attempt))
                else:
                    logger.error(f"Failed to add batch after {self.config.max_retries} attempts")
                    raise
    
    def delete(self, ids: Iterable[str]) -> None:
        """
        Delete records from the vector store.
        
        Args:
            ids: IDs of records to delete
        """
        ids_list = list(ids)
        if not ids_list:
            return
        
        try:
            self._collection.delete(ids=ids_list)
            
            # Clear cache after deletion
            if self.cache:
                self.cache.clear()
            
            # Update metrics
            self.metrics.total_deletes += len(ids_list)
            self.metrics.total_documents = self._collection.count()
            
            logger.info(f"Deleted {len(ids_list)} records from vector store")
            
        except Exception as e:
            logger.error(f"Failed to delete records: {e}")
            self.metrics.failed_operations += 1
            self.metrics.last_error = str(e)
            raise
    
    def clear(self) -> None:
        """Clear all records from the vector store"""
        try:
            # Delete and recreate collection
            self._client.delete_collection(self.config.collection_name)
            self._collection = self._client.create_collection(
                name=self.config.collection_name,
                metadata={
                    "hnsw:space": self.config.distance_metric,
                    "created_at": time.time()
                }
            )
            
            # Clear cache
            if self.cache:
                self.cache.clear()
            
            # Reset metrics
            self.metrics.total_documents = 0
            
            logger.info("Cleared all records from vector store")
            
        except Exception as e:
            logger.error(f"Failed to clear vector store: {e}")
            self.metrics.failed_operations += 1
            self.metrics.last_error = str(e)
            raise
    
    def count(self) -> int:
        """Get total number of records in the store"""
        return self._collection.count()
    
    def query(self,
              query_texts: List[str],
              *,
              top_k: int = 5,
              filters: Optional[Dict[str, Any]] = None,
              hybrid: bool = False,
              alpha: float = 0.7) -> List[List[Tuple[VectorRecord, float]]]:
        """
        Query the vector store with optional hybrid search.
        
        Args:
            query_texts: List of query strings
            top_k: Number of results per query
            filters: Metadata filters
            hybrid: Enable hybrid search (dense + BM25)
            alpha: Weight for dense embeddings (1-alpha for BM25)
            
        Returns:
            List of results for each query
        """
        results = []
        
        for query_text in query_texts:
            start_time = time.time()
            
            # Check cache
            cache_key = None
            if self.cache:
                cache_key = self.cache.make_key(
                    query_text, 
                    top_k=top_k, 
                    filters=filters,
                    hybrid=hybrid,
                    alpha=alpha
                )
                cached_results = self.cache.get(cache_key)
                if cached_results is not None:
                    self.metrics.cache_hits += 1
                    results.append(cached_results)
                    continue
                else:
                    self.metrics.cache_misses += 1
            
            # Perform query
            query_results = self._query_single(
                query_text, 
                top_k=top_k,
                filters=filters,
                hybrid=hybrid,
                alpha=alpha
            )
            
            # Cache results
            if self.cache and cache_key:
                self.cache.set(cache_key, query_results)
            
            results.append(query_results)
            
            # Update metrics
            query_time = time.time() - start_time
            self.metrics.total_queries += 1
            self.metrics.avg_query_time = (
                (self.metrics.avg_query_time * (self.metrics.total_queries - 1) + query_time)
                / self.metrics.total_queries
            )
            
            # Log slow queries
            if self.config.log_slow_queries and query_time > self.config.slow_query_threshold:
                logger.warning(f"Slow query ({query_time:.2f}s): {query_text[:100]}")
        
        return results
    
    def _query_single(self,
                      query_text: str,
                      top_k: int,
                      filters: Optional[Dict[str, Any]],
                      hybrid: bool,
                      alpha: float) -> List[Tuple[VectorRecord, float]]:
        """Query for a single text"""
        try:
            # Prepare query parameters
            n_results = top_k * 3 if hybrid else top_k  # Get more for hybrid reranking
            
            # Convert filters to ChromaDB where clause
            where_clause = self._prepare_filters(filters) if filters else None
            
            # Query collection
            results = self._collection.query(
                query_texts=[query_text],
                n_results=n_results,
                where=where_clause,
                include=["documents", "metadatas", "distances"]
            )
            
            # Extract results
            docs = results["documents"][0]
            metas = results["metadatas"][0]
            distances = results["distances"][0]
            ids = results["ids"][0]
            
            # Convert distances to similarities (assuming cosine distance)
            similarities = [1.0 - d for d in distances]
            
            # Apply hybrid reranking if requested
            if hybrid and self.config.enable_hybrid:
                similarities = self._hybrid_rerank(
                    query_text, 
                    docs, 
                    similarities,
                    alpha
                )
            
            # Create VectorRecord objects and sort by score
            records_with_scores = []
            for i in range(min(len(docs), top_k)):
                record = VectorRecord(
                    id=ids[i],
                    text=docs[i],
                    embedding=None,  # Don't return embeddings
                    metadata=metas[i]
                )
                records_with_scores.append((record, float(similarities[i])))
            
            # Sort by score (highest first)
            records_with_scores.sort(key=lambda x: x[1], reverse=True)
            
            return records_with_scores
            
        except Exception as e:
            logger.error(f"Query failed: {e}")
            self.metrics.failed_operations += 1
            self.metrics.last_error = str(e)
            return []
    
    def _hybrid_rerank(self, 
                       query: str, 
                       docs: List[str], 
                       dense_scores: List[float],
                       alpha: float) -> List[float]:
        """
        Rerank results using hybrid scoring (dense + BM25).
        
        Args:
            query: Query text
            docs: Retrieved documents
            dense_scores: Dense embedding scores
            alpha: Weight for dense scores
            
        Returns:
            Hybrid scores
        """
        # Simple keyword matching (BM25 approximation)
        query_terms = set(query.lower().split())
        keyword_scores = []
        
        for doc in docs:
            doc_terms = set(doc.lower().split())
            # Jaccard similarity
            intersection = len(query_terms & doc_terms)
            union = len(query_terms | doc_terms)
            score = intersection / max(1, union)
            keyword_scores.append(score)
        
        # Normalize scores
        dense_scores = np.array(dense_scores)
        keyword_scores = np.array(keyword_scores)
        
        if len(dense_scores) > 1:
            dense_scores = (dense_scores - dense_scores.min()) / (dense_scores.max() - dense_scores.min() + 1e-9)
        if len(keyword_scores) > 1:
            keyword_scores = (keyword_scores - keyword_scores.min()) / (keyword_scores.max() - keyword_scores.min() + 1e-9)
        
        # Combine scores
        hybrid_scores = alpha * dense_scores + (1 - alpha) * keyword_scores
        
        return hybrid_scores.tolist()
    
    def _prepare_filters(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert generic filters to ChromaDB where clause.
        
        Args:
            filters: Generic filter dictionary
            
        Returns:
            ChromaDB-compatible where clause
        """
        where_clause = {}
        
        for key, value in filters.items():
            if isinstance(value, list):
                # Handle list filters (IN operator)
                where_clause[key] = {"$in": value}
            elif isinstance(value, dict):
                # Pass through complex filters
                where_clause[key] = value
            else:
                # Simple equality
                where_clause[key] = value
        
        return where_clause
    
    def _sanitize_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitize metadata for ChromaDB storage.
        
        Ensures all values are JSON-serializable.
        """
        sanitized = {}
        
        for key, value in metadata.items():
            if value is None:
                continue
            elif isinstance(value, (str, int, float, bool)):
                sanitized[key] = value
            elif isinstance(value, (list, tuple)):
                # Convert to list and ensure elements are serializable
                sanitized[key] = [str(v) if not isinstance(v, (str, int, float, bool)) else v for v in value]
            elif isinstance(value, dict):
                # Recursively sanitize nested dicts
                sanitized[key] = self._sanitize_metadata(value)
            else:
                # Convert to string
                sanitized[key] = str(value)
        
        return sanitized
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics"""
        return self.metrics.to_dict()
    
    def optimize_collection(self) -> None:
        """
        Optimize the collection for better performance.
        
        This might involve:
        - Rebuilding indexes
        - Compacting storage
        - Updating statistics
        """
        try:
            # ChromaDB doesn't expose direct optimization APIs
            # But we can trigger some maintenance operations
            
            # Get collection info
            collection_info = {
                "name": self._collection.name,
                "count": self._collection.count(),
                "metadata": self._collection.metadata
            }
            
            logger.info(f"Collection info: {collection_info}")
            
            # Clear cache to ensure fresh queries
            if self.cache:
                self.cache.clear()
                logger.info("Cleared query cache")
            
        except Exception as e:
            logger.error(f"Failed to optimize collection: {e}")
            self.metrics.last_error = str(e)


# Example usage
if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    
    from ..base_store import EmbeddingModel
    
    # Initialize with persistence
    config = ChromaDBConfig(
        collection_name="capex_test",
        persist_directory="./chroma_data",
        enable_caching=True,
        enable_hybrid=True
    )
    
    embedder = EmbeddingModel("sentence-transformers/all-MiniLM-L6-v2")
    store = EnhancedChromaDBStore(embedder, config)
    
    # Add some test documents
    test_records = [
        VectorRecord(
            id="doc1",
            text="Capital expenditure proposal for new equipment",
            metadata={"type": "proposal", "amount": 500000}
        ),
        VectorRecord(
            id="doc2", 
            text="ROI analysis shows 25% return over 3 years",
            metadata={"type": "analysis", "roi": 0.25}
        )
    ]
    
    store.add(test_records)
    
    # Query
    results = store.query(
        ["What is the ROI?"],
        top_k=2,
        hybrid=True
    )
    
    print(f"Found {len(results[0])} results")
    for record, score in results[0]:
        print(f"  Score: {score:.3f} - {record.text[:50]}...")
    
    # Show metrics
    print(f"\nMetrics: {store.get_metrics()}")