"""
Retriever Factory - Factory for creating retrieval components.
"""

from typing import Any, Dict, List, Optional, Type
import logging

from .base_retriever import BaseRetriever
from .vector_retriever import VectorRetriever
from .bm25_retriever import BM25Retriever
from .hybrid_retriever import HybridRetriever

logger = logging.getLogger(__name__)

class RetrieverFactory:
    """Factory for creating retrieval components based on type."""
    
    # Registry of available retrievers
    _retrievers: Dict[str, Type[BaseRetriever]] = {
        "vector": VectorRetriever,
        "bm25": BM25Retriever,
        "text": BM25Retriever,  # Alias for BM25
        "hybrid": HybridRetriever,
        "default": HybridRetriever
    }
    
    @classmethod
    def create_retriever(
        self,
        retriever_type: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseRetriever]:
        """
        Create a retriever for the given type.
        
        Args:
            retriever_type: Type of retriever to create
            config: Retriever configuration
            
        Returns:
            Retriever instance or None if not supported
        """
        try:
            # Normalize retriever type
            normalized_type = retriever_type.lower().strip()
            
            # Get retriever class
            retriever_class = self._retrievers.get(normalized_type)
            if not retriever_class:
                logger.warning(f"No retriever available for type: {retriever_type}")
                return None
            
            # Create retriever instance
            retriever = retriever_class(config or {})
            logger.info(f"Created {retriever_class.__name__} for type: {retriever_type}")
            
            return retriever
            
        except Exception as e:
            logger.error(f"Failed to create retriever for {retriever_type}: {e}")
            return None
    
    @classmethod
    def create_retriever_by_requirements(
        self,
        requirements: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseRetriever]:
        """
        Create a retriever based on requirements.
        
        Args:
            requirements: Requirements dict with keys like 'vector_search', 'text_search', etc.
            config: Retriever configuration
            
        Returns:
            Retriever instance or None if no suitable retriever found
        """
        try:
            # Determine retriever type based on requirements
            retriever_type = self._determine_retriever_type(requirements)
            if not retriever_type:
                logger.warning(f"No suitable retriever found for requirements: {requirements}")
                return None
            
            # Merge requirements into config
            retriever_config = config or {}
            retriever_config.update(requirements)
            
            return self.create_retriever(retriever_type, retriever_config)
            
        except Exception as e:
            logger.error(f"Failed to create retriever for requirements {requirements}: {e}")
            return None
    
    @classmethod
    def get_available_types(self) -> List[str]:
        """Get list of available retriever types."""
        return list(self._retrievers.keys())
    
    @classmethod
    def get_retriever_capabilities(self) -> Dict[str, List[str]]:
        """Get capabilities of each retriever type."""
        return {
            "vector": [
                "vector_similarity_search",
                "cosine_similarity",
                "euclidean_distance",
                "embedding_based_retrieval",
                "similarity_threshold_filtering",
                "metadata_filtering",
                "reranking"
            ],
            "bm25": [
                "text_search",
                "bm25_ranking",
                "full_text_search",
                "stopword_removal",
                "term_filtering",
                "keyword_search",
                "metadata_filtering",
                "reranking"
            ],
            "hybrid": [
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
        }
    
    @classmethod
    def register_retriever(
        self,
        retriever_type: str,
        retriever_class: Type[BaseRetriever]
    ) -> None:
        """
        Register a new retriever for a type.
        
        Args:
            retriever_type: Type name to register
            retriever_class: Retriever class to register
        """
        if not issubclass(retriever_class, BaseRetriever):
            raise ValueError(f"Retriever class must inherit from BaseRetriever")
        
        self._retrievers[retriever_type] = retriever_class
        logger.info(f"Registered {retriever_class.__name__} for type: {retriever_type}")
    
    @classmethod
    def get_retriever_info(self) -> Dict[str, Any]:
        """Get information about available retrievers."""
        info = {
            "available_types": self.get_available_types(),
            "capabilities": self.get_retriever_capabilities(),
            "retriever_count": len(self._retrievers),
            "retrievers": {}
        }
        
        # Get info for each retriever
        for retriever_type, retriever_class in self._retrievers.items():
            try:
                # Create temporary instance to get info
                temp_retriever = retriever_class()
                info["retrievers"][retriever_type] = {
                    "class": retriever_class.__name__,
                    "type": temp_retriever.get_retriever_type(),
                    "supported_features": temp_retriever.get_supported_features(),
                    "retriever_info": temp_retriever.get_retriever_info()
                }
            except Exception as e:
                logger.warning(f"Failed to get info for {retriever_class.__name__}: {e}")
                info["retrievers"][retriever_type] = {
                    "class": retriever_class.__name__,
                    "error": str(e)
                }
        
        return info
    
    @classmethod
    def _determine_retriever_type(self, requirements: Dict[str, Any]) -> Optional[str]:
        """Determine the best retriever type based on requirements."""
        # Check for specific requirements
        if requirements.get("vector_search") and requirements.get("text_search"):
            return "hybrid"
        elif requirements.get("vector_search"):
            return "vector"
        elif requirements.get("text_search") or requirements.get("keyword_search"):
            return "bm25"
        
        # Check for embedding requirements
        if requirements.get("embeddings") or requirements.get("similarity_search"):
            return "vector"
        
        # Check for text processing requirements
        if requirements.get("full_text_search") or requirements.get("bm25"):
            return "bm25"
        
        # Default to hybrid for maximum capability
        return "hybrid"
