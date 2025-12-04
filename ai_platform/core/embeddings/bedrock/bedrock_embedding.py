"""
AWS Bedrock Embedding Provider using LangChain.
"""

from typing import List, Dict, Any, Optional
import asyncio
import logging
import time

from langchain_aws import BedrockEmbeddings

from ai_platform.core.embeddings.base_embedding import BaseEmbedding
from ai_platform.core.model.embedding.embedding_result import EmbeddingResult
from ai_platform.core.model.embedding.embedding_config import BedrockEmbeddingConfig

logger = logging.getLogger(__name__)


class BedrockEmbedding(BaseEmbedding):
    """AWS Bedrock embedding model integration."""
    
    def __init__(self, config: Optional[BedrockEmbeddingConfig] = None):
        # Use provided config or create default
        if config is None:
            self.config = BedrockEmbeddingConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
        
        # AWS Bedrock settings from Pydantic config
        self.region_name = self.config.region_name
        self.model_id = self.config.model_id
        self.aws_access_key_id = self.config.aws_access_key_id
        self.aws_secret_access_key = self.config.aws_secret_access_key
        self.aws_session_token = self.config.aws_session_token
        
        # Batch processing settings
        self.max_batch_size = self.config.max_batch_size
        self.max_concurrent_requests = self.config.max_concurrent_requests
        
        # Initialize LangChain BedrockEmbeddings
        self._embeddings = None
        self._initialize_embeddings()
    
    def _get_config_class(self):
        """Get the Bedrock-specific config class."""
        return BedrockEmbeddingConfig
    
    def _initialize_embeddings(self):
        """Initialize LangChain BedrockEmbeddings."""
        try:
            # Prepare credential kwargs
            credential_kwargs = {
                "region_name": self.region_name,
                "model_id": self.model_id
            }
            
            # Add explicit credentials if provided
            if self.aws_access_key_id:
                credential_kwargs["aws_access_key_id"] = self.aws_access_key_id
            if self.aws_secret_access_key:
                credential_kwargs["aws_secret_access_key"] = self.aws_secret_access_key
            if self.aws_session_token:
                credential_kwargs["aws_session_token"] = self.aws_session_token
            
            # Initialize LangChain BedrockEmbeddings
            self._embeddings = BedrockEmbeddings(**credential_kwargs)
            
            self.logger.info(f"Initialized LangChain BedrockEmbeddings with model: {self.model_id}")
            
        except ImportError:
            self.logger.error("langchain_aws not available. Install with: pip install langchain-aws")
            self._embeddings = None
        except Exception as e:
            self.logger.error(f"Failed to initialize LangChain BedrockEmbeddings: {e}")
            self._embeddings = None
    
    
    async def embed_text(self, text: str) -> EmbeddingResult:
        """
        Generate embedding for a single text using LangChain.
        
        Args:
            text: Text to embed
            
        Returns:
            EmbeddingResult with embedding or error
        """
        if not self._embeddings:
            return EmbeddingResult(
                success=False,
                error="LangChain BedrockEmbeddings not initialized"
            )
        
        if not self.validate_text(text):
            return EmbeddingResult(
                success=False,
                error="Invalid text input"
            )
        
        try:
            # Truncate text if needed
            text = self.truncate_text(text)
            
            # Use LangChain to generate embedding
            loop = asyncio.get_event_loop()
            embedding = await loop.run_in_executor(
                None,
                self._embeddings.embed_query,
                text
            )
            
            return EmbeddingResult(
                success=True,
                embeddings=[embedding],
                model_name=self.model_id,
                dimensions=len(embedding)
            )
            
        except Exception as e:
            self.logger.error(f"LangChain Bedrock embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"LangChain Bedrock embedding failed: {str(e)}"
            )
    
    async def embed_batch(self, texts: List[str]) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts using LangChain.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        if not self._embeddings:
            return EmbeddingResult(
                success=False,
                error="LangChain BedrockEmbeddings not initialized"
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
            # Split texts into batches based on max_batch_size
            batches = self._split_into_batches(valid_texts, self.max_batch_size)
            print(f"Starting batch processing: {len(valid_texts)} texts → {len(batches)} batches (max {self.max_batch_size} per batch, max {self.max_concurrent_requests} concurrent)")
                        
            # Process batches with concurrency control
            all_embeddings = await self._process_batches_parallel(batches)
            
            # Flatten results
            embeddings = []
            for batch_embeddings in all_embeddings:
                embeddings.extend(batch_embeddings)
            
            print(f"Batch processing summary: {len(embeddings)} total embeddings generated from {len(valid_texts)} input texts")
            
            return EmbeddingResult(
                success=True,
                embeddings=embeddings,
                model_name=self.model_id,
                dimensions=len(embeddings[0]) if embeddings else 0
            )
            
        except Exception as e:
            self.logger.error(f"LangChain Bedrock batch embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"LangChain Bedrock batch embedding failed: {str(e)}"
            )
    
    def _split_into_batches(self, texts: List[str], batch_size: int) -> List[List[str]]:
        """
        Split texts into batches of specified size.
        
        Args:
            texts: List of texts to split
            batch_size: Maximum size of each batch
            
        Returns:
            List of text batches
        """
        batches = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batches.append(batch)
        return batches
    
    async def _process_batches_parallel(self, batches: List[List[str]]) -> List[List[List[float]]]:
        """
        Process multiple batches in parallel with concurrency control.
        
        Args:
            batches: List of text batches to process
            
        Returns:
            List of embedding batches
        """
        semaphore = asyncio.Semaphore(self.max_concurrent_requests)
        
        async def process_single_batch(batch: List[str]) -> List[List[float]]:
            """Process a single batch of texts."""
            async with semaphore:
                try:
                    loop = asyncio.get_event_loop()
                    embeddings = await loop.run_in_executor(
                        None,
                        self._embeddings.embed_documents,
                        batch
                    )
                    print(f"Processed batch of {len(batch)} texts")
                    return embeddings
                except Exception as e:
                    self.logger.error(f"Failed to process batch: {e}")
                    raise
        
        # Process all batches concurrently
        tasks = [process_single_batch(batch) for batch in batches]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any exceptions
        embeddings = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(f"Batch {i} failed: {result}")
                raise result
            embeddings.append(result)
        
        return embeddings
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the embedding model.
        
        Returns:
            Dictionary with model information
        """
        return {
            "provider": "bedrock",
            "model_id": self.model_id,
            "region_name": self.region_name,
            "dimensions": self.dimensions,
            "max_batch_size": self.max_batch_size,
            "max_concurrent_requests": self.max_concurrent_requests
        }
