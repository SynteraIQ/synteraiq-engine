"""
Chunker Factory - Factory for creating text chunkers.
"""

from typing import Any, Dict, List, Optional, Type
import logging

from .base_chunker import BaseChunker
from .semantic_chunker import SemanticChunker
from .layout_chunker import LayoutChunker
from .page_aware_semantic_chunker import PageAwareSemanticChunker

logger = logging.getLogger(__name__)

class ChunkerFactory:
    """Factory for creating text chunkers based on strategy."""
    
    # Registry of available chunkers
    _chunkers: Dict[str, Type[BaseChunker]] = {
        "semantic": SemanticChunker,
        "layout": LayoutChunker,
        "page_aware_semantic": PageAwareSemanticChunker,
        "fixed": LayoutChunker,  # Use layout chunker as fallback for fixed chunking
        "default": SemanticChunker
    }
    
    @classmethod
    def create_chunker(
        self,
        strategy: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseChunker]:
        """
        Create a chunker for the given strategy.
        
        Args:
            strategy: Chunking strategy name
            config: Chunker configuration
            
        Returns:
            Chunker instance or None if not supported
        """
        try:
            # Normalize strategy name
            normalized_strategy = strategy.lower().strip()
            
            # Get chunker class
            chunker_class = self._chunkers.get(normalized_strategy)
            if not chunker_class:
                logger.warning(f"No chunker available for strategy: {strategy}")
                return None
            
            # Create chunker instance
            chunker = chunker_class(config or {})
            logger.info(f"Created {chunker_class.__name__} for strategy: {strategy}")
            
            return chunker
            
        except Exception as e:
            logger.error(f"Failed to create chunker for {strategy}: {e}")
            return None
    
    @classmethod
    def get_available_strategies(self) -> List[str]:
        """Get list of available chunking strategies."""
        return list(self._chunkers.keys())
    
    @classmethod
    def register_chunker(
        self,
        strategy: str,
        chunker_class: Type[BaseChunker]
    ) -> None:
        """
        Register a new chunker for a strategy.
        
        Args:
            strategy: Strategy name to register
            chunker_class: Chunker class to register
        """
        if not issubclass(chunker_class, BaseChunker):
            raise ValueError(f"Chunker class must inherit from BaseChunker")
        
        self._chunkers[strategy] = chunker_class
        logger.info(f"Registered {chunker_class.__name__} for strategy: {strategy}")
    
    @classmethod
    def get_chunker_info(self) -> Dict[str, Any]:
        """Get information about available chunkers."""
        info = {
            "available_strategies": self.get_available_strategies(),
            "chunker_count": len(self._chunkers),
            "chunkers": {}
        }
        
        # Get info for each chunker
        for strategy, chunker_class in self._chunkers.items():
            try:
                # Create temporary instance to get info
                temp_chunker = chunker_class()
                info["chunkers"][strategy] = {
                    "class": chunker_class.__name__,
                    "strategy": temp_chunker.get_chunking_strategy(),
                    "supported_features": temp_chunker.get_supported_features()
                }
            except Exception as e:
                logger.warning(f"Failed to get info for {chunker_class.__name__}: {e}")
                info["chunkers"][strategy] = {
                    "class": chunker_class.__name__,
                    "error": str(e)
                }
        
        return info
