"""
Base Embedding Class - Abstract base class for all embedding providers.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Union, Type
import logging

from ..model.embedding import EmbeddingResult, BaseEmbeddingConfig

logger = logging.getLogger(__name__)


class BaseEmbedding(ABC):
    """Abstract base class for embedding providers."""
    
    def __init__(self, config: Optional[Union[BaseEmbeddingConfig, Dict[str, Any]]] = None):
        """
        Initialize the embedding provider.
        
        Args:
            config: Configuration object or dictionary for the embedding provider
        """
        # Convert dict to Pydantic model if needed
        if isinstance(config, dict):
            self.config = self._get_config_class()(**config)
        elif isinstance(config, BaseEmbeddingConfig):
            self.config = config
        else:
            self.config = self._get_config_class()()
        
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        
        # Extract common settings from Pydantic model
        self.model_name = self.config.model_name
        self.dimensions = self.config.dimensions
        self.batch_size = self.config.batch_size
        self.max_text_length = self.config.max_text_length
        self.timeout = self.config.timeout
        self.retry_attempts = self.config.retry_attempts
    
    def _get_config_class(self) -> Type[BaseEmbeddingConfig]:
        """Get the appropriate config class for this embedder."""
        return BaseEmbeddingConfig
    
    @abstractmethod
    async def embed_text(self, text: str) -> EmbeddingResult:
        """
        Generate embedding for a single text.
        
        Args:
            text: Text to embed
            
        Returns:
            EmbeddingResult with embedding or error
        """
        pass
    
    @abstractmethod
    async def embed_batch(self, texts: List[str]) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        pass
    
    @abstractmethod
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the embedding model.
        
        Returns:
            Dictionary with model information
        """
        pass
    
    def validate_text(self, text: str) -> bool:
        """
        Validate text for embedding.
        
        Args:
            text: Text to validate
            
        Returns:
            True if text is valid, False otherwise
        """
        if not text or not isinstance(text, str):
            return False
        
        if len(text.strip()) == 0:
            return False
        
        if len(text) > self.max_text_length:
            self.logger.warning(f"Text length {len(text)} exceeds max length {self.max_text_length}")
            return False
        
        return True
    
    def truncate_text(self, text: str) -> str:
        """
        Truncate text to maximum length if needed.
        
        Args:
            text: Text to truncate
            
        Returns:
            Truncated text
        """
        if len(text) <= self.max_text_length:
            return text
        
        # Truncate and add ellipsis
        truncated = text[:self.max_text_length - 3] + "..."
        self.logger.warning(f"Text truncated from {len(text)} to {len(truncated)} characters")
        return truncated
