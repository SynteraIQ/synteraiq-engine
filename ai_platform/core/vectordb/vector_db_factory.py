"""
Vector Database Factory - Factory for creating vector databases.
"""

from typing import Optional, Type, Dict
import logging

from ai_platform.core.vectordb.base_vector_db import BaseVectorDB
from ai_platform.core.vectordb import PineconeVectorDB
from ai_platform.core.model.vectordb.vector_models import VectorDBConfig

logger = logging.getLogger(__name__)


class VectorDBFactory:
    """Factory for creating vector databases based on provider type."""
    
    # Registry of available vector databases
    _vector_dbs: Dict[str, Type[BaseVectorDB]] = {}
    if PineconeVectorDB:
        _vector_dbs["pinecone"] = PineconeVectorDB
    
    @classmethod
    def create_vector_db(
        cls,
        provider: str,
        config: Optional[VectorDBConfig] = None
    ) -> Optional[BaseVectorDB]:
        """
        Create a vector database for the given provider.
        
        Args:
            provider: Vector database provider name
            config: Vector database configuration
            
        Returns:
            Vector database instance or None if not supported
        """
        try:
            # Normalize provider name
            normalized_provider = provider.lower().strip()
            
            # Get vector database class
            vector_db_class = cls._vector_dbs.get(normalized_provider)
            if not vector_db_class:
                logger.warning(f"No vector database available for provider: {provider}")
                return None
            
            # Create vector database instance
            vector_db = vector_db_class(config)
            logger.info(f"Created {vector_db_class.__name__} for provider: {provider}")
            
            return vector_db
            
        except Exception as e:
            logger.error(f"Failed to create vector database for {provider}: {e}")
            return None
    
    @classmethod
    def get_available_providers(cls) -> list:
        """Get list of available vector database providers."""
        return list(cls._vector_dbs.keys())
    
    @classmethod
    def get_provider_info(cls, provider: str) -> Dict:
        """
        Get information about a specific provider.
        
        Args:
            provider: Provider name
            
        Returns:
            Dictionary with provider information
        """
        provider_lower = provider.lower().strip()
        
        if provider_lower not in cls._vector_dbs:
            return {"error": f"Provider '{provider}' not found"}
        
        vector_db_class = cls._vector_dbs[provider_lower]
        
        return {
            "provider": provider_lower,
            "class_name": vector_db_class.__name__,
            "module": vector_db_class.__module__,
            "description": vector_db_class.__doc__ or "No description available"
        }
