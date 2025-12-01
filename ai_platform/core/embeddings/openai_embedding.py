"""
OpenAI Embedding Provider - OpenAI embedding model integration.
"""

from typing import List, Dict, Any, Optional
import asyncio
import logging

try:
    import openai
except ImportError as exc:
    raise ImportError(
        "openai package is required for OpenAIEmbedding. Install openai>=1.0.0."
    ) from exc

from ai_platform.core.embeddings.base_embedding import BaseEmbedding
from ai_platform.core.model.embedding.embedding_result import EmbeddingResult
from ai_platform.core.model.embedding.embedding_config import OpenAIEmbeddingConfig

logger = logging.getLogger(__name__)


class OpenAIEmbedding(BaseEmbedding):
    """OpenAI embedding model integration."""
    
    def __init__(self, config: Optional[OpenAIEmbeddingConfig] = None):
        # Use provided config or create default
        if config is None:
            self.config = OpenAIEmbeddingConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
        
        # OpenAI-specific settings from Pydantic config
        self.api_key = self.config.api_key
        self.organization = self.config.organization
        self.base_url = self.config.base_url
        self.requests_per_minute = self.config.requests_per_minute
        self.tokens_per_minute = self.config.tokens_per_minute
        
        # Model-specific settings
        self.max_tokens = self._get_model_max_tokens(self.model_name)
        
        # Initialize OpenAI client
        self._client = None
        self._initialize_client()
    
    def _get_config_class(self):
        """Get the OpenAI-specific config class."""
        return OpenAIEmbeddingConfig
    
    def _initialize_client(self):
        """Initialize OpenAI client."""
        try:            
            self._client = openai.AsyncOpenAI(
                api_key=self.api_key,
                organization=self.organization,
                base_url=self.base_url
            )
            
            self.logger.info(f"Initialized OpenAI embedding client with model: {self.model_name}")
            
        except ImportError:
            self.logger.error("OpenAI library not available. Install with: pip install openai")
            self._client = None
        except Exception as e:
            self.logger.error(f"Failed to initialize OpenAI client: {e}")
            self._client = None
    
    def _get_model_dimensions(self, model_name: str) -> int:
        """Get embedding dimensions for the model."""
        dimension_map = {
            "text-embedding-ada-002": 1536,
            "text-embedding-3-small": 1536,
            "text-embedding-3-large": 3072,
        }
        return dimension_map.get(model_name, 1536)
    
    def _get_model_max_tokens(self, model_name: str) -> int:
        """Get maximum tokens for the model."""
        token_map = {
            "text-embedding-ada-002": 8191,
            "text-embedding-3-small": 8191,
            "text-embedding-3-large": 8191,
        }
        return token_map.get(model_name, 8191)
    
    async def embed_text(self, text: str) -> EmbeddingResult:
        """
        Generate embedding for a single text.
        
        Args:
            text: Text to embed
            
        Returns:
            EmbeddingResult with embedding or error
        """
        if not self._client:
            return EmbeddingResult(
                success=False,
                error="OpenAI client not initialized"
            )
        
        if not self.validate_text(text):
            return EmbeddingResult(
                success=False,
                error="Invalid text input"
            )
        
        try:
            # Truncate text if needed
            text = self.truncate_text(text)
            
            response = await self._client.embeddings.create(
                model=self.model_name,
                input=text,
                encoding_format="float"
            )
            
            embedding = response.data[0].embedding
            
            return EmbeddingResult(
                success=True,
                embeddings=[embedding],
                model_name=self.model_name,
                dimensions=len(embedding),
                usage={
                    "prompt_tokens": response.usage.prompt_tokens,
                    "total_tokens": response.usage.total_tokens
                }
            )
            
        except Exception as e:
            self.logger.error(f"OpenAI embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"OpenAI embedding failed: {str(e)}"
            )
    
    async def embed_batch(self, texts: List[str]) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        if not self._client:
            return EmbeddingResult(
                success=False,
                error="OpenAI client not initialized"
            )
        
        if not texts:
            return EmbeddingResult(
                success=False,
                error="No texts provided"
            )
        
        # Validate and truncate texts
        valid_texts = []
        for text in texts:
            if self.validate_text(text):
                valid_texts.append(self.truncate_text(text))
            else:
                self.logger.warning(f"Skipping invalid text: {text[:50]}...")
        
        if not valid_texts:
            return EmbeddingResult(
                success=False,
                error="No valid texts to embed"
            )
        
        try:
            response = await self._client.embeddings.create(
                model=self.model_name,
                input=valid_texts,
                encoding_format="float"
            )
            
            embeddings = [data.embedding for data in response.data]
            
            return EmbeddingResult(
                success=True,
                embeddings=embeddings,
                model_name=self.model_name,
                dimensions=len(embeddings[0]) if embeddings else 0,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens,
                    "total_tokens": response.usage.total_tokens
                }
            )
            
        except Exception as e:
            self.logger.error(f"OpenAI batch embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"OpenAI batch embedding failed: {str(e)}"
            )
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the embedding model.
        
        Returns:
            Dictionary with model information
        """
        return {
            "provider": "openai",
            "model_name": self.model_name,
            "dimensions": self.dimensions,
            "max_tokens": self.max_tokens,
            "base_url": self.base_url,
            "organization": self.organization
        }
