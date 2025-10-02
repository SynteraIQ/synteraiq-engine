"""
Embedder Factory - Factory for creating embedding models.
"""

from typing import Any, Dict, List, Optional, Type
import logging

from .base_embedder import BaseEmbedder
from .openai_embedder import OpenAIEmbedder
from .local_embedder import LocalEmbedder

logger = logging.getLogger(__name__)

class EmbedderFactory:
    """Factory for creating embedding models based on provider."""
    
    # Registry of available embedders
    _embedders: Dict[str, Type[BaseEmbedder]] = {
        "openai": OpenAIEmbedder,
        "local": LocalEmbedder,
        "sentence-transformers": LocalEmbedder,
        "default": LocalEmbedder
    }
    
    @classmethod
    def create_embedder(
        self,
        provider: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseEmbedder]:
        """
        Create an embedder for the given provider.
        
        Args:
            provider: Embedding provider name
            config: Embedder configuration
            
        Returns:
            Embedder instance or None if not supported
        """
        try:
            # Normalize provider name
            normalized_provider = provider.lower().strip()
            
            # Get embedder class
            embedder_class = self._embedders.get(normalized_provider)
            if not embedder_class:
                logger.warning(f"No embedder available for provider: {provider}")
                return None
            
            # Create embedder instance
            embedder = embedder_class(config or {})
            logger.info(f"Created {embedder_class.__name__} for provider: {provider}")
            
            return embedder
            
        except Exception as e:
            logger.error(f"Failed to create embedder for {provider}: {e}")
            return None
    
    @classmethod
    def create_embedder_by_model(
        self,
        model_name: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseEmbedder]:
        """
        Create an embedder based on model name.
        
        Args:
            model_name: Model name (e.g., 'text-embedding-ada-002', 'all-MiniLM-L6-v2')
            config: Embedder configuration
            
        Returns:
            Embedder instance or None if not supported
        """
        try:
            # Detect provider from model name
            provider = self._detect_provider_from_model(model_name)
            if not provider:
                logger.warning(f"Could not detect provider for model: {model_name}")
                return None
            
            # Add model name to config
            embedder_config = config or {}
            embedder_config["model_name"] = model_name
            
            return self.create_embedder(provider, embedder_config)
            
        except Exception as e:
            logger.error(f"Failed to create embedder for model {model_name}: {e}")
            return None
    
    @classmethod
    def get_available_providers(self) -> List[str]:
        """Get list of available embedding providers."""
        return list(self._embedders.keys())
    
    @classmethod
    def get_available_models(self) -> Dict[str, List[str]]:
        """Get list of available models by provider."""
        return {
            "openai": [
                "text-embedding-ada-002",
                "text-embedding-3-small",
                "text-embedding-3-large",
                "text-embedding-3-small-256",
                "text-embedding-3-large-1024"
            ],
            "local": [
                "all-MiniLM-L6-v2",
                "all-MiniLM-L12-v2",
                "all-mpnet-base-v2",
                "all-distilroberta-v1",
                "paraphrase-multilingual-MiniLM-L12-v2",
                "paraphrase-multilingual-mpnet-base-v2"
            ]
        }
    
    @classmethod
    def register_embedder(
        self,
        provider: str,
        embedder_class: Type[BaseEmbedder]
    ) -> None:
        """
        Register a new embedder for a provider.
        
        Args:
            provider: Provider name to register
            embedder_class: Embedder class to register
        """
        if not issubclass(embedder_class, BaseEmbedder):
            raise ValueError(f"Embedder class must inherit from BaseEmbedder")
        
        self._embedders[provider] = embedder_class
        logger.info(f"Registered {embedder_class.__name__} for provider: {provider}")
    
    @classmethod
    def get_embedder_info(self) -> Dict[str, Any]:
        """Get information about available embedders."""
        info = {
            "available_providers": self.get_available_providers(),
            "available_models": self.get_available_models(),
            "embedder_count": len(self._embedders),
            "embedders": {}
        }
        
        # Get info for each embedder
        for provider, embedder_class in self._embedders.items():
            try:
                # Create temporary instance to get info
                temp_embedder = embedder_class()
                info["embedders"][provider] = {
                    "class": embedder_class.__name__,
                    "model_info": temp_embedder.get_model_info(),
                    "embedder_info": temp_embedder.get_embedder_info()
                }
            except Exception as e:
                logger.warning(f"Failed to get info for {embedder_class.__name__}: {e}")
                info["embedders"][provider] = {
                    "class": embedder_class.__name__,
                    "error": str(e)
                }
        
        return info
    
    @classmethod
    def _detect_provider_from_model(self, model_name: str) -> Optional[str]:
        """Detect provider from model name."""
        model_name_lower = model_name.lower()
        
        # OpenAI models
        if any(prefix in model_name_lower for prefix in [
            "text-embedding", "ada-002", "gpt-3", "gpt-4"
        ]):
            return "openai"
        
        # Local/sentence-transformers models
        if any(prefix in model_name_lower for prefix in [
            "all-minilm", "all-mpnet", "all-distilroberta", "paraphrase-multilingual"
        ]):
            return "local"
        
        # Default to local for unknown models
        return "local"

