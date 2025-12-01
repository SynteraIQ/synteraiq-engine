"""
Embedding Factory - Factory for creating embedding providers.
"""

from typing import Any, Dict, List, Optional, Type
import logging

from ai_platform.core.embeddings.base_embedding import BaseEmbedding

try:
    from ai_platform.core.embeddings.openai_embedding import OpenAIEmbedding
except ImportError:
    OpenAIEmbedding = None

try:
    from ai_platform.core.embeddings.hugging_face.sentence_transformers.sentence_transformers_embedding import (
        SentenceTransformersEmbedding,
    )
except ImportError:
    SentenceTransformersEmbedding = None

try:
    from ai_platform.core.embeddings.bedrock.bedrock_embedding import BedrockEmbedding
except ImportError:
    BedrockEmbedding = None
from ai_platform.core.model.embedding.embedding_config import (
    BaseEmbeddingConfig,
    OpenAIEmbeddingConfig,
    SentenceTransformersConfig,
    BedrockEmbeddingConfig
)

logger = logging.getLogger(__name__)


class EmbeddingFactory:
    """Factory for creating embedding providers based on provider name."""
    
    # Registry of available embedders
    _embedders: Dict[str, Type[BaseEmbedding]] = {}
    if OpenAIEmbedding:
        _embedders["openai"] = OpenAIEmbedding
    if SentenceTransformersEmbedding:
        _embedders["sentence-transformers"] = SentenceTransformersEmbedding
        _embedders["huggingface"] = SentenceTransformersEmbedding
    if BedrockEmbedding:
        _embedders["bedrock"] = BedrockEmbedding
        _embedders["aws"] = BedrockEmbedding
    
    @classmethod
    def create_embedding(
        cls,
        provider: str,
        config: Optional[BaseEmbeddingConfig] = None
    ) -> Optional[BaseEmbedding]:
        """
        Create an embedding provider for the given provider name.
        
        Args:
            provider: Embedding provider name
            config: Embedding configuration (Pydantic model)
            
        Returns:
            Embedding instance or None if not supported
        """
        try:
            # Normalize provider name
            normalized_provider = provider.lower().strip()
            
            # Get embedder class
            embedder_class = cls._embedders.get(normalized_provider)
            if not embedder_class:
                logger.warning(f"No embedder available for provider: {provider}")
                return None
            
            # Create embedder instance
            embedder = embedder_class(config)
            logger.info(f"Created {embedder_class.__name__} for provider: {provider}")
            
            return embedder
            
        except Exception as e:
            logger.error(f"Failed to create embedder for {provider}: {e}")
            return None
    
    @classmethod
    def create_embedding_by_model(
        cls,
        model_name: str,
        config: Optional[BaseEmbeddingConfig] = None
    ) -> Optional[BaseEmbedding]:
        """
        Create an embedding provider based on model name.
        
        Args:
            model_name: Model name (e.g., 'text-embedding-3-small', 'all-MiniLM-L6-v2')
            config: Embedding configuration (Pydantic model)
            
        Returns:
            Embedding instance or None if not supported
        """
        try:
            # Detect provider from model name
            provider = cls._detect_provider_from_model(model_name)
            if not provider:
                logger.warning(f"Could not detect provider for model: {model_name}")
                return None
            
            # Create a new config with updated model_name
            if config is None:
                # Create default config with model_name
                embedder_config = BaseEmbeddingConfig(model_name=model_name)
            else:
                # Create a new config with updated model_name
                embedder_config = config.model_copy(update={"model_name": model_name})
            
            return cls.create_embedding(provider, embedder_config)
            
        except Exception as e:
            logger.error(f"Failed to create embedder for model {model_name}: {e}")
            return None
    
    @classmethod
    def _detect_provider_from_model(cls, model_name: str) -> Optional[str]:
        """
        Detect provider from model name.
        
        Args:
            model_name: Model name
            
        Returns:
            Provider name or None if not detected
        """
        model_name_lower = model_name.lower()
        
        # OpenAI models
        if any(prefix in model_name_lower for prefix in ["text-embedding", "ada-002", "3-small", "3-large"]):
            return "openai"
        
        # Sentence Transformers models
        if any(prefix in model_name_lower for prefix in ["all-minilm", "all-mpnet", "paraphrase", "sentence-transformers"]):
            return "sentence-transformers"
        
        # AWS Bedrock models
        if any(prefix in model_name_lower for prefix in ["titan-embed", "cohere.embed", "amazon."]):
            return "bedrock"
        
        return None
    
    @classmethod
    def get_available_providers(cls) -> List[str]:
        """Get list of available embedding providers."""
        return list(cls._embedders.keys())
    
    @classmethod
    def get_available_models(cls) -> Dict[str, List[str]]:
        """Get list of available models by provider."""
        return {
            "openai": [
                "text-embedding-ada-002",
                "text-embedding-3-small",
                "text-embedding-3-large"
            ],
            "sentence-transformers": [
                "all-MiniLM-L6-v2",
                "all-mpnet-base-v2",
                "all-MiniLM-L12-v2",
                "paraphrase-multilingual-MiniLM-L12-v2",
                "paraphrase-multilingual-mpnet-base-v2"
            ],
            "bedrock": [
                "amazon.titan-embed-text-v1",
                "amazon.titan-embed-text-v2",
                "cohere.embed-english-v3",
                "cohere.embed-multilingual-v3"
            ]
        }
    
    @classmethod
    def get_provider_info(cls, provider: str) -> Dict[str, Any]:
        """
        Get information about a specific provider.
        
        Args:
            provider: Provider name
            
        Returns:
            Dictionary with provider information
        """
        provider_lower = provider.lower().strip()
        
        if provider_lower not in cls._embedders:
            return {"error": f"Provider '{provider}' not found"}
        
        embedder_class = cls._embedders[provider_lower]
        
        return {
            "provider": provider_lower,
            "class_name": embedder_class.__name__,
            "module": embedder_class.__module__,
            "available_models": cls.get_available_models().get(provider_lower, [])
        }
