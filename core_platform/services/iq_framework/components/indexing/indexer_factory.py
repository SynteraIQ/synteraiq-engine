"""
Indexer Factory - Factory for creating search indexers.
"""

from typing import Any, Dict, List, Optional, Type
import logging

from .base_indexer import BaseIndexer
from .vector_indexer import VectorIndexer
from .bm25_indexer import BM25Indexer
from .hybrid_indexer import HybridIndexer

logger = logging.getLogger(__name__)

class IndexerFactory:
    """Factory for creating search indexers based on type."""
    
    # Registry of available indexers
    _indexers: Dict[str, Type[BaseIndexer]] = {
        "vector": VectorIndexer,
        "bm25": BM25Indexer,
        "text": BM25Indexer,  # Alias for BM25
        "hybrid": HybridIndexer,
        "default": HybridIndexer
    }
    
    @classmethod
    def create_indexer(
        self,
        indexer_type: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseIndexer]:
        """
        Create an indexer for the given type.
        
        Args:
            indexer_type: Type of indexer to create
            config: Indexer configuration
            
        Returns:
            Indexer instance or None if not supported
        """
        try:
            # Normalize indexer type
            normalized_type = indexer_type.lower().strip()
            
            # Get indexer class
            indexer_class = self._indexers.get(normalized_type)
            if not indexer_class:
                logger.warning(f"No indexer available for type: {indexer_type}")
                return None
            
            # Create indexer instance
            indexer = indexer_class(config or {})
            logger.info(f"Created {indexer_class.__name__} for type: {indexer_type}")
            
            return indexer
            
        except Exception as e:
            logger.error(f"Failed to create indexer for {indexer_type}: {e}")
            return None
    
    @classmethod
    def create_indexer_by_requirements(
        self,
        requirements: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseIndexer]:
        """
        Create an indexer based on requirements.
        
        Args:
            requirements: Requirements dict with keys like 'vector_search', 'text_search', etc.
            config: Indexer configuration
            
        Returns:
            Indexer instance or None if no suitable indexer found
        """
        try:
            # Determine indexer type based on requirements
            indexer_type = self._determine_indexer_type(requirements)
            if not indexer_type:
                logger.warning(f"No suitable indexer found for requirements: {requirements}")
                return None
            
            # Merge requirements into config
            indexer_config = config or {}
            indexer_config.update(requirements)
            
            return self.create_indexer(indexer_type, indexer_config)
            
        except Exception as e:
            logger.error(f"Failed to create indexer for requirements {requirements}: {e}")
            return None
    
    @classmethod
    def get_available_types(self) -> List[str]:
        """Get list of available indexer types."""
        return list(self._indexers.keys())
    
    @classmethod
    def get_indexer_capabilities(self) -> Dict[str, List[str]]:
        """Get capabilities of each indexer type."""
        return {
            "vector": [
                "vector_similarity_search",
                "cosine_similarity",
                "euclidean_distance",
                "hnsw_indexing",
                "embedding_based_search"
            ],
            "bm25": [
                "text_search",
                "bm25_ranking",
                "full_text_search",
                "stopword_removal",
                "term_filtering",
                "keyword_search"
            ],
            "hybrid": [
                "hybrid_search",
                "vector_similarity_search",
                "bm25_text_search",
                "weighted_fusion",
                "reciprocal_rank_fusion",
                "comb_sum_fusion",
                "multi_modal_search"
            ]
        }
    
    @classmethod
    def register_indexer(
        self,
        indexer_type: str,
        indexer_class: Type[BaseIndexer]
    ) -> None:
        """
        Register a new indexer for a type.
        
        Args:
            indexer_type: Type name to register
            indexer_class: Indexer class to register
        """
        if not issubclass(indexer_class, BaseIndexer):
            raise ValueError(f"Indexer class must inherit from BaseIndexer")
        
        self._indexers[indexer_type] = indexer_class
        logger.info(f"Registered {indexer_class.__name__} for type: {indexer_type}")
    
    @classmethod
    def get_indexer_info(self) -> Dict[str, Any]:
        """Get information about available indexers."""
        info = {
            "available_types": self.get_available_types(),
            "capabilities": self.get_indexer_capabilities(),
            "indexer_count": len(self._indexers),
            "indexers": {}
        }
        
        # Get info for each indexer
        for indexer_type, indexer_class in self._indexers.items():
            try:
                # Create temporary instance to get info
                temp_indexer = indexer_class()
                info["indexers"][indexer_type] = {
                    "class": indexer_class.__name__,
                    "type": temp_indexer.get_indexer_type(),
                    "supported_features": temp_indexer.get_supported_features(),
                    "indexer_info": temp_indexer.get_indexer_info()
                }
            except Exception as e:
                logger.warning(f"Failed to get info for {indexer_class.__name__}: {e}")
                info["indexers"][indexer_type] = {
                    "class": indexer_class.__name__,
                    "error": str(e)
                }
        
        return info
    
    @classmethod
    def _determine_indexer_type(self, requirements: Dict[str, Any]) -> Optional[str]:
        """Determine the best indexer type based on requirements."""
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

