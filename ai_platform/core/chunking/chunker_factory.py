"""
Chunker Factory - Factory for creating chunkers.
"""

from typing import Optional, Type, Dict
import logging

from ai_platform.core.chunking.base_chunker import BaseChunker
from ai_platform.core.chunking.vanila_chunker import VanillaChunker
from ai_platform.core.chunking.sliding_chunker import SlidingChunker
from ai_platform.core.chunking.page_chunker import PageChunker
from ai_platform.core.chunking.semantic_chunker import SemanticChunker
from ai_platform.core.model.chunker.chunker_config import (
    BaseChunkerConfig,
    VanillaChunkerConfig,
    SlidingChunkerConfig,
    PageChunkerConfig,
    SemanticChunkerConfig
)

logger = logging.getLogger(__name__)


class ChunkerFactory:
    """Factory for creating chunkers based on chunker type."""
    
    # Registry of available chunkers
    _chunkers: Dict[str, Type[BaseChunker]] = {
        "vanilla": VanillaChunker,
        "sliding": SlidingChunker,
        "page": PageChunker,
        "semantic": SemanticChunker,
    }
    
    @classmethod
    def create_chunker(
        cls,
        chunker_type: str,
        config: Optional[BaseChunkerConfig] = None
    ) -> Optional[BaseChunker]:
        """
        Create a chunker for the given type.
        
        Args:
            chunker_type: Type of chunker to create
            config: Chunker configuration
            
        Returns:
            Chunker instance or None if not supported
        """
        try:
            # Normalize chunker type
            normalized_type = chunker_type.lower().strip()
            
            # Get chunker class
            chunker_class = cls._chunkers.get(normalized_type)
            if not chunker_class:
                logger.warning(f"No chunker available for type: {chunker_type}")
                return None
            
            # Create chunker instance
            chunker = chunker_class(config)
            logger.info(f"Created {chunker_class.__name__} for type: {chunker_type}")
            
            return chunker
            
        except Exception as e:
            logger.error(f"Failed to create chunker for {chunker_type}: {e}")
            return None
    
    @classmethod
    def get_available_chunkers(cls) -> list:
        """Get list of available chunker types."""
        return list(cls._chunkers.keys())
    
    @classmethod
    def get_chunker_info(cls, chunker_type: str) -> Dict:
        """
        Get information about a specific chunker.
        
        Args:
            chunker_type: Chunker type
            
        Returns:
            Dictionary with chunker information
        """
        chunker_type_lower = chunker_type.lower().strip()
        
        if chunker_type_lower not in cls._chunkers:
            return {"error": f"Chunker type '{chunker_type}' not found"}
        
        chunker_class = cls._chunkers[chunker_type_lower]
        
        return {
            "chunker_type": chunker_type_lower,
            "class_name": chunker_class.__name__,
            "module": chunker_class.__module__,
            "description": chunker_class.__doc__ or "No description available"
        }
