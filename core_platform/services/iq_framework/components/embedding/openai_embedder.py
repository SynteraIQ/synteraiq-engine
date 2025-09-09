"""
OpenAI Embedder - OpenAI embedding model integration.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging

from .base_embedder import BaseEmbedder, EmbeddingResult

logger = logging.getLogger(__name__)

class OpenAIEmbedder(BaseEmbedder):
    """OpenAI embedding model integration."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # OpenAI-specific settings
        self.api_key = self.config.get("api_key")
        self.model_name = self.config.get("model_name", "text-embedding-ada-002")
        self.organization = self.config.get("organization")
        self.base_url = self.config.get("base_url", "https://api.openai.com/v1")
        
        # Model-specific settings
        self.embedding_dimension = self._get_model_dimension(self.model_name)
        self.max_tokens = self._get_model_max_tokens(self.model_name)
        
        # Rate limiting
        self.requests_per_minute = self.config.get("requests_per_minute", 60)
        self.tokens_per_minute = self.config.get("tokens_per_minute", 150000)
        
        # Initialize OpenAI client
        self._client = None
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize OpenAI client."""
        try:
            import openai
            
            # Configure OpenAI client
            openai.api_key = self.api_key
            if self.organization:
                openai.organization = self.organization
            
            # Create client instance
            self._client = openai.OpenAI(
                api_key=self.api_key,
                organization=self.organization,
                base_url=self.base_url
            )
            
            logger.info(f"Initialized OpenAI client with model: {self.model_name}")
            
        except ImportError:
            logger.error("OpenAI library not available. Install with: pip install openai")
            self._client = None
        except Exception as e:
            logger.error(f"Failed to initialize OpenAI client: {e}")
            self._client = None
    
    def _get_model_dimension(self, model_name: str) -> int:
        """Get embedding dimension for model."""
        dimensions = {
            "text-embedding-ada-002": 1536,
            "text-embedding-3-small": 1536,
            "text-embedding-3-large": 3072,
            "text-embedding-3-small-256": 256,
            "text-embedding-3-large-1024": 1024,
        }
        return dimensions.get(model_name, 1536)
    
    def _get_model_max_tokens(self, model_name: str) -> int:
        """Get max tokens for model."""
        max_tokens = {
            "text-embedding-ada-002": 8191,
            "text-embedding-3-small": 8191,
            "text-embedding-3-large": 8191,
            "text-embedding-3-small-256": 8191,
            "text-embedding-3-large-1024": 8191,
        }
        return max_tokens.get(model_name, 8191)
    
    async def embed_text(
        self,
        text: str,
        options: Optional[Dict[str, Any]] = None
    ) -> EmbeddingResult:
        """
        Generate embedding for a single text using OpenAI.
        
        Args:
            text: Text to embed
            options: Embedding options
            
        Returns:
            EmbeddingResult with embedding or error
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not self.validate_text(text):
                return EmbeddingResult(
                    success=False,
                    error="Invalid text for embedding"
                )
            
            if not self._client:
                return EmbeddingResult(
                    success=False,
                    error="OpenAI client not initialized"
                )
            
            # Check cache first
            cached_embedding = await self._get_cached_embedding(text)
            if cached_embedding:
                return EmbeddingResult(
                    success=True,
                    embeddings=[cached_embedding],
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                    metadata={"cached": True, "model": self.model_name}
                )
            
            # Preprocess text
            processed_text = self._preprocess_text(text)
            
            # Generate embedding
            embedding = await self._generate_embedding(processed_text, options)
            
            # Cache result
            await self._cache_embedding(text, embedding)
            
            return EmbeddingResult(
                success=True,
                embeddings=[embedding],
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={"cached": False, "model": self.model_name}
            )
            
        except Exception as e:
            logger.error(f"OpenAI embedding failed: {e}", exc_info=True)
            return EmbeddingResult(
                success=False,
                error=f"OpenAI embedding failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def embed_batch(
        self,
        texts: List[str],
        options: Optional[Dict[str, Any]] = None
    ) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts using OpenAI.
        
        Args:
            texts: List of texts to embed
            options: Embedding options
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate inputs
            valid_texts = self.validate_texts(texts)
            if not valid_texts:
                return EmbeddingResult(
                    success=False,
                    error="No valid texts for embedding"
                )
            
            if not self._client:
                return EmbeddingResult(
                    success=False,
                    error="OpenAI client not initialized"
                )
            
            # Check cache for all texts
            cached_embeddings = []
            uncached_texts = []
            uncached_indices = []
            
            for i, text in enumerate(valid_texts):
                cached_embedding = await self._get_cached_embedding(text)
                if cached_embedding:
                    cached_embeddings.append((i, cached_embedding))
                else:
                    uncached_texts.append(text)
                    uncached_indices.append(i)
            
            # Generate embeddings for uncached texts
            new_embeddings = []
            if uncached_texts:
                new_embeddings = await self._generate_batch_embeddings(uncached_texts, options)
                
                # Cache new embeddings
                for text, embedding in zip(uncached_texts, new_embeddings):
                    await self._cache_embedding(text, embedding)
            
            # Combine cached and new embeddings in correct order
            all_embeddings = [None] * len(valid_texts)
            
            # Add cached embeddings
            for i, embedding in cached_embeddings:
                all_embeddings[i] = embedding
            
            # Add new embeddings
            for i, embedding in zip(uncached_indices, new_embeddings):
                all_embeddings[i] = embedding
            
            # Calculate cache hit rate
            cache_hit_rate = len(cached_embeddings) / len(valid_texts) if valid_texts else 0
            
            return EmbeddingResult(
                success=True,
                embeddings=all_embeddings,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "cached_count": len(cached_embeddings),
                    "new_count": len(new_embeddings),
                    "cache_hit_rate": cache_hit_rate,
                    "model": self.model_name
                }
            )
            
        except Exception as e:
            logger.error(f"OpenAI batch embedding failed: {e}", exc_info=True)
            return EmbeddingResult(
                success=False,
                error=f"OpenAI batch embedding failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _generate_embedding(
        self,
        text: str,
        options: Optional[Dict[str, Any]]
    ) -> List[float]:
        """Generate embedding for a single text."""
        try:
            # Prepare request
            request_data = {
                "model": self.model_name,
                "input": text
            }
            
            # Add options if provided
            if options:
                if "encoding_format" in options:
                    request_data["encoding_format"] = options["encoding_format"]
                if "dimensions" in options:
                    request_data["dimensions"] = options["dimensions"]
            
            # Make API call
            response = self._client.embeddings.create(**request_data)
            
            # Extract embedding
            embedding = response.data[0].embedding
            
            return embedding
            
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise
    
    async def _generate_batch_embeddings(
        self,
        texts: List[str],
        options: Optional[Dict[str, Any]]
    ) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        try:
            # Prepare request
            request_data = {
                "model": self.model_name,
                "input": texts
            }
            
            # Add options if provided
            if options:
                if "encoding_format" in options:
                    request_data["encoding_format"] = options["encoding_format"]
                if "dimensions" in options:
                    request_data["dimensions"] = options["dimensions"]
            
            # Make API call
            response = self._client.embeddings.create(**request_data)
            
            # Extract embeddings
            embeddings = [item.embedding for item in response.data]
            
            return embeddings
            
        except Exception as e:
            logger.error(f"OpenAI batch API call failed: {e}")
            raise
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the OpenAI embedding model."""
        return {
            "provider": "openai",
            "model_name": self.model_name,
            "embedding_dimension": self.embedding_dimension,
            "max_tokens": self.max_tokens,
            "requests_per_minute": self.requests_per_minute,
            "tokens_per_minute": self.tokens_per_minute,
            "base_url": self.base_url,
            "organization": self.organization,
            "client_initialized": self._client is not None
        }

