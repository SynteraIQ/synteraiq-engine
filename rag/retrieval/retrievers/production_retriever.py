# rag/retrieval/retrievers/production_retriever.py
"""
Production-grade retriever with multi-stage pipeline and optimizations.

Generic retriever with caching, fusion, and performance features.
Domain-specific logic should be in specialized retrievers (e.g., CapExRetriever).
"""

from __future__ import annotations
import logging
import time
import hashlib
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from functools import lru_cache

from .base_retriever import BaseRetriever, Query, RetrievedChunk, _QueryExpander
from ..rerankers.base_reranker import BaseReranker
from ...vectorstore.base_store import BaseVectorStore

logger = logging.getLogger(__name__)


@dataclass
class ProductionQuery(Query):
    """Production query with advanced options"""
    # Retrieval strategy
    use_hybrid: bool = True
    use_reranking: bool = True
    alpha: float = 0.7  # Dense vs sparse weight
    
    # Performance options
    use_cache: bool = True
    cache_ttl: int = 3600  # seconds
    
    # Multi-stage retrieval
    initial_k: int = 20  # Retrieve more for reranking
    enable_fusion: bool = True
    fusion_method: str = "rrf"  # rrf, weighted_sum, max
    
    # Result quality
    min_score: float = 0.1
    enable_diversity: bool = True
    diversity_threshold: float = 0.9


@dataclass 
class RetrievalMetrics:
    """Metrics for monitoring retrieval performance"""
    total_queries: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    avg_latency: float = 0.0
    avg_results_count: float = 0.0
    fusion_stats: Dict[str, int] = field(default_factory=dict)
    rerank_stats: Dict[str, int] = field(default_factory=dict)
    
    def update_query(self, latency: float, results_count: int, 
                    cache_hit: bool, used_fusion: bool, used_rerank: bool):
        """Update metrics for a query"""
        self.total_queries += 1
        
        if cache_hit:
            self.cache_hits += 1
        else:
            self.cache_misses += 1
        
        # Update averages
        self.avg_latency = (
            (self.avg_latency * (self.total_queries - 1) + latency) 
            / self.total_queries
        )
        self.avg_results_count = (
            (self.avg_results_count * (self.total_queries - 1) + results_count) 
            / self.total_queries
        )
        
        # Update feature usage
        if used_fusion:
            self.fusion_stats['used'] = self.fusion_stats.get('used', 0) + 1
        if used_rerank:
            self.rerank_stats['used'] = self.rerank_stats.get('used', 0) + 1


class QueryCache:
    """Query result cache with TTL support"""
    
    def __init__(self, ttl_seconds: int = 3600, max_size: int = 1000):
        self.cache: Dict[str, Tuple[List[Any], float]] = {}
        self.ttl = ttl_seconds
        self.max_size = max_size
    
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
        """Cache query results with size management"""
        # Simple LRU: remove oldest if at capacity
        if len(self.cache) >= self.max_size:
            oldest = min(self.cache.items(), key=lambda x: x[1][1])
            del self.cache[oldest[0]]
        
        self.cache[key] = (results, time.time())
    
    def clear(self) -> None:
        """Clear all cached results"""
        self.cache.clear()
    
    def make_key(self, query: Query, **kwargs) -> str:
        """Create cache key from query parameters"""
        key_data = {
            'text': query.text,
            'filters': query.filters,
            'top_k': query.top_k,
            **kwargs
        }
        key_str = str(sorted(key_data.items()))
        return hashlib.md5(key_str.encode()).hexdigest()


class ResultsFusion:
    """Fuse results from multiple retrieval strategies"""
    
    @staticmethod
    def fuse(results_list: List[List[RetrievedChunk]], 
             method: str = "rrf",
             weights: Optional[List[float]] = None) -> List[RetrievedChunk]:
        """
        Fuse multiple result lists.
        
        Args:
            results_list: List of result lists
            method: Fusion method (rrf, weighted_sum, max)
            weights: Optional weights for weighted_sum
            
        Returns:
            Fused and ranked results
        """
        if not results_list:
            return []
        
        if len(results_list) == 1:
            return results_list[0]
        
        if method == "rrf":
            return ResultsFusion._reciprocal_rank_fusion(results_list)
        elif method == "weighted_sum":
            return ResultsFusion._weighted_sum_fusion(results_list, weights)
        elif method == "max":
            return ResultsFusion._max_score_fusion(results_list)
        else:
            raise ValueError(f"Unknown fusion method: {method}")
    
    @staticmethod
    def _reciprocal_rank_fusion(results_list: List[List[RetrievedChunk]], 
                                k: float = 60.0) -> List[RetrievedChunk]:
        """Reciprocal Rank Fusion"""
        doc_scores = {}
        
        for results in results_list:
            for rank, doc in enumerate(results):
                if doc.id not in doc_scores:
                    doc_scores[doc.id] = {'doc': doc, 'score': 0.0}
                
                # RRF score: 1 / (k + rank)
                rrf_score = 1.0 / (k + rank + 1)
                doc_scores[doc.id]['score'] += rrf_score
        
        # Create fused results
        fused_results = []
        for item in doc_scores.values():
            chunk = RetrievedChunk(
                id=item['doc'].id,
                text=item['doc'].text,
                score=item['score'],
                metadata=item['doc'].metadata
            )
            fused_results.append(chunk)
        
        return sorted(fused_results, key=lambda x: x.score, reverse=True)
    
    @staticmethod
    def _weighted_sum_fusion(results_list: List[List[RetrievedChunk]], 
                            weights: Optional[List[float]]) -> List[RetrievedChunk]:
        """Weighted sum of normalized scores"""
        if weights is None:
            weights = [1.0] * len(results_list)
        
        doc_scores = {}
        
        for i, results in enumerate(results_list):
            if results:
                # Normalize scores
                max_score = max(doc.score for doc in results)
                min_score = min(doc.score for doc in results)
                score_range = max_score - min_score if max_score != min_score else 1.0
                
                for doc in results:
                    normalized = (doc.score - min_score) / score_range
                    
                    if doc.id not in doc_scores:
                        doc_scores[doc.id] = {'doc': doc, 'score': 0.0}
                    
                    doc_scores[doc.id]['score'] += weights[i] * normalized
        
        # Create fused results
        fused_results = []
        for item in doc_scores.values():
            chunk = RetrievedChunk(
                id=item['doc'].id,
                text=item['doc'].text,
                score=item['score'],
                metadata=item['doc'].metadata
            )
            fused_results.append(chunk)
        
        return sorted(fused_results, key=lambda x: x.score, reverse=True)
    
    @staticmethod
    def _max_score_fusion(results_list: List[List[RetrievedChunk]]) -> List[RetrievedChunk]:
        """Take maximum score for each document"""
        doc_scores = {}
        
        for results in results_list:
            for doc in results:
                if doc.id not in doc_scores or doc.score > doc_scores[doc.id]['score']:
                    doc_scores[doc.id] = {'doc': doc, 'score': doc.score}
        
        fused_results = []
        for item in doc_scores.values():
            chunk = RetrievedChunk(
                id=item['doc'].id,
                text=item['doc'].text,
                score=item['score'],
                metadata=item['doc'].metadata
            )
            fused_results.append(chunk)
        
        return sorted(fused_results, key=lambda x: x.score, reverse=True)


class DiversityEnforcer:
    """Enforce diversity in search results"""
    
    @staticmethod
    def diversify(results: List[RetrievedChunk], 
                 threshold: float = 0.9) -> List[RetrievedChunk]:
        """
        Remove near-duplicate results.
        
        Args:
            results: List of results
            threshold: Similarity threshold for deduplication
            
        Returns:
            Diversified results
        """
        if len(results) <= 1:
            return results
        
        diverse = [results[0]]  # Always include top result
        
        for candidate in results[1:]:
            is_diverse = True
            candidate_words = set(candidate.text.lower().split())
            
            for selected in diverse:
                selected_words = set(selected.text.lower().split())
                
                # Jaccard similarity
                intersection = len(candidate_words & selected_words)
                union = len(candidate_words | selected_words)
                similarity = intersection / max(union, 1)
                
                if similarity > threshold:
                    is_diverse = False
                    break
            
            if is_diverse:
                diverse.append(candidate)
        
        return diverse


class ProductionRetriever(BaseRetriever):
    """
    Production-grade retriever with advanced features.
    
    Features:
    - Multi-strategy retrieval
    - Results fusion
    - Query caching
    - Reranking support
    - Diversity enforcement
    - Performance monitoring
    """
    
    def __init__(self, 
                 store: BaseVectorStore,
                 reranker: Optional[BaseReranker] = None,
                 enable_caching: bool = True,
                 cache_size: int = 1000,
                 cache_ttl: int = 3600):
        """
        Initialize production retriever.
        
        Args:
            store: Vector store instance
            reranker: Optional reranker
            enable_caching: Enable query caching
            cache_size: Maximum cache entries
            cache_ttl: Cache TTL in seconds
        """
        self.store = store
        self.reranker = reranker
        
        # Initialize components
        self.query_expander = _QueryExpander()
        self.results_fusion = ResultsFusion()
        self.diversity_enforcer = DiversityEnforcer()
        
        # Caching
        self.enable_caching = enable_caching
        if enable_caching:
            self.cache = QueryCache(cache_ttl, cache_size)
        else:
            self.cache = None
        
        # Metrics
        self.metrics = RetrievalMetrics()
        
        logger.info("Initialized ProductionRetriever")
    
    def retrieve(self, query: Query) -> List[RetrievedChunk]:
        """
        Retrieve documents with production features.
        
        Args:
            query: Query object
            
        Returns:
            List of retrieved chunks
        """
        # Convert to production query if needed
        if isinstance(query, ProductionQuery):
            prod_query = query
        else:
            prod_query = ProductionQuery(
                text=query.text,
                filters=query.filters,
                top_k=query.top_k,
                expand=query.expand
            )
        
        return self._retrieve_production(prod_query)
    
    def _retrieve_production(self, query: ProductionQuery) -> List[RetrievedChunk]:
        """
        Main production retrieval pipeline.
        
        Args:
            query: Production query
            
        Returns:
            List of retrieved chunks
        """
        start_time = time.time()
        
        # Check cache
        cache_key = None
        if self.cache and query.use_cache:
            cache_key = self.cache.make_key(
                query,
                use_hybrid=query.use_hybrid,
                alpha=query.alpha
            )
            cached = self.cache.get(cache_key)
            if cached is not None:
                self.metrics.update_query(
                    time.time() - start_time,
                    len(cached),
                    cache_hit=True,
                    used_fusion=False,
                    used_rerank=False
                )
                return cached
        
        try:
            # Step 1: Query expansion
            if query.expand:
                queries = self.query_expander.expand(query.text)
            else:
                queries = [query.text]
            
            # Step 2: Multi-strategy retrieval
            all_results = []
            
            # Semantic retrieval
            semantic_results = self._retrieve_semantic(
                queries, query
            )
            if semantic_results:
                all_results.append(semantic_results)
            
            # Hybrid retrieval (if different from semantic)
            if query.use_hybrid:
                hybrid_results = self._retrieve_hybrid(
                    queries, query
                )
                if hybrid_results:
                    all_results.append(hybrid_results)
            
            # Step 3: Results fusion
            if query.enable_fusion and len(all_results) > 1:
                fused = self.results_fusion.fuse(
                    all_results,
                    method=query.fusion_method
                )
            else:
                fused = all_results[0] if all_results else []
            
            # Step 4: Reranking
            if query.use_reranking and self.reranker and fused:
                fused = self.reranker.rerank(
                    query.text,
                    fused,
                    min(len(fused), query.initial_k)
                )
            
            # Step 5: Score filtering
            fused = [r for r in fused if r.score >= query.min_score]
            
            # Step 6: Diversity enforcement
            if query.enable_diversity:
                fused = self.diversity_enforcer.diversify(
                    fused,
                    query.diversity_threshold
                )
            
            # Step 7: Final selection
            results = fused[:query.top_k]
            
            # Cache results
            if self.cache and cache_key:
                self.cache.set(cache_key, results)
            
            # Update metrics
            self.metrics.update_query(
                time.time() - start_time,
                len(results),
                cache_hit=False,
                used_fusion=query.enable_fusion and len(all_results) > 1,
                used_rerank=query.use_reranking and self.reranker is not None
            )
            
            return results
            
        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            return []
    
    def _retrieve_semantic(self, queries: List[str], 
                          query: ProductionQuery) -> List[RetrievedChunk]:
        """Pure semantic retrieval"""
        results = []
        
        for q_text in queries:
            try:
                raw = self.store.query(
                    [q_text],
                    top_k=query.initial_k,
                    filters=query.filters,
                    hybrid=False
                )
                
                for result_list in raw:
                    for record, score in result_list:
                        chunk = RetrievedChunk(
                            id=record.id,
                            text=record.text,
                            score=score,
                            metadata=record.metadata
                        )
                        results.append(chunk)
                        
            except Exception as e:
                logger.warning(f"Semantic retrieval failed for '{q_text}': {e}")
        
        return results
    
    def _retrieve_hybrid(self, queries: List[str], 
                        query: ProductionQuery) -> List[RetrievedChunk]:
        """Hybrid retrieval"""
        results = []
        
        for q_text in queries:
            try:
                raw = self.store.query(
                    [q_text],
                    top_k=query.initial_k,
                    filters=query.filters,
                    hybrid=True,
                    alpha=query.alpha
                )
                
                for result_list in raw:
                    for record, score in result_list:
                        chunk = RetrievedChunk(
                            id=record.id,
                            text=record.text,
                            score=score,
                            metadata=record.metadata
                        )
                        results.append(chunk)
                        
            except Exception as e:
                logger.warning(f"Hybrid retrieval failed for '{q_text}': {e}")
        
        return results
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get retrieval metrics"""
        return {
            'total_queries': self.metrics.total_queries,
            'cache_hit_rate': (
                self.metrics.cache_hits / max(self.metrics.total_queries, 1)
            ),
            'avg_latency': self.metrics.avg_latency,
            'avg_results_count': self.metrics.avg_results_count,
            'fusion_usage': self.metrics.fusion_stats.get('used', 0),
            'rerank_usage': self.metrics.rerank_stats.get('used', 0),
            'cache_size': len(self.cache.cache) if self.cache else 0
        }
    
    def clear_cache(self):
        """Clear query cache"""
        if self.cache:
            self.cache.clear()


# Example usage
if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    
    # Example production query
    query = ProductionQuery(
        text="Find relevant documents",
        use_hybrid=True,
        use_reranking=True,
        enable_fusion=True,
        enable_diversity=True,
        top_k=5
    )
    
    print(f"Production query: {query}")
    print("Would retrieve with multi-stage pipeline...")