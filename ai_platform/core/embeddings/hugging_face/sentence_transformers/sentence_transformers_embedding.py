"""
HuggingFace Sentence Transformers Embedding Provider - Local embedding model integration.
"""

from typing import List, Dict, Any, Optional
import asyncio
import logging

try:
    from sentence_transformers import SentenceTransformer
except ImportError as exc:
    raise ImportError(
        "sentence-transformers package is required for SentenceTransformersEmbedding."
    ) from exc

from ai_platform.core.embeddings.base_embedding import BaseEmbedding
from ai_platform.core.model.embedding.embedding_result import EmbeddingResult
from ai_platform.core.model.embedding.embedding_config import SentenceTransformersConfig

logger = logging.getLogger(__name__)


class SentenceTransformersEmbedding(BaseEmbedding):
    """HuggingFace sentence-transformers embedding model integration."""
    
    def __init__(self, config: Optional[SentenceTransformersConfig] = None):
        # Use provided config or create default
        if config is None:
            self.config = SentenceTransformersConfig()
        else:
            self.config = config
        
        # Initialize base class with the config
        super().__init__(self.config)
        
        # Model settings from Pydantic config
        self.model_path = self.config.model_path
        self.device = self.config.device
        
        # Initialize model
        self._model = None
        self._initialize_model()
    
    def _get_config_class(self):
        """Get the Sentence Transformers-specific config class."""
        return SentenceTransformersConfig
    
    def _initialize_model(self):
        """Initialize the sentence-transformers model."""
        try:            
            # Load model
            if self.model_path:
                self._model = SentenceTransformer(self.model_path, device=self.device)
            else:
                self._model = SentenceTransformer(self.model_name, device=self.device)
            
            self.logger.info(f"Initialized sentence-transformers model: {self.model_name}")
            
        except ImportError:
            self.logger.error("sentence-transformers not available. Install with: pip install sentence-transformers")
            self._model = None
        except Exception as e:
            self.logger.error(f"Failed to initialize sentence-transformers model: {e}")
            self._model = None
    
    def _get_model_dimensions(self, model_name: str) -> int:
        """Get embedding dimensions for the model."""
        dimension_map = {
            "all-MiniLM-L6-v2": 384,
            "all-mpnet-base-v2": 768,
            "all-MiniLM-L12-v2": 384,
            "paraphrase-multilingual-MiniLM-L12-v2": 384,
            "paraphrase-multilingual-mpnet-base-v2": 768,
        }
        return dimension_map.get(model_name, 384)
    
    async def embed_text(self, text: str) -> EmbeddingResult:
        """
        Generate embedding for a single text.
        
        Args:
            text: Text to embed
            
        Returns:
            EmbeddingResult with embedding or error
        """
        if not self._model:
            return EmbeddingResult(
                success=False,
                error="Sentence-transformers model not initialized"
            )
        
        if not self.validate_text(text):
            return EmbeddingResult(
                success=False,
                error="Invalid text input"
            )
        
        try:
            # Truncate text if needed
            text = self.truncate_text(text)
            
            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            embedding = await loop.run_in_executor(
                None, 
                self._model.encode, 
                [text]
            )
            
            return EmbeddingResult(
                success=True,
                embeddings=[embedding[0].tolist()],
                model_name=self.model_name,
                dimensions=len(embedding[0])
            )
            
        except Exception as e:
            self.logger.error(f"Sentence-transformers embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"Sentence-transformers embedding failed: {str(e)}"
            )
    
    async def embed_batch(self, texts: List[str]) -> EmbeddingResult:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            EmbeddingResult with embeddings or error
        """
        if not self._model:
            return EmbeddingResult(
                success=False,
                error="Sentence-transformers model not initialized"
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
            # Process in batches to avoid memory issues
            all_embeddings = []
            
            for i in range(0, len(valid_texts), self.batch_size):
                batch_texts = valid_texts[i:i + self.batch_size]
                
                # Run in thread pool to avoid blocking
                loop = asyncio.get_event_loop()
                batch_embeddings = await loop.run_in_executor(
                    None, 
                    self._model.encode, 
                    batch_texts
                )
                
                all_embeddings.extend([emb.tolist() for emb in batch_embeddings])
            
            return EmbeddingResult(
                success=True,
                embeddings=all_embeddings,
                model_name=self.model_name,
                dimensions=len(all_embeddings[0]) if all_embeddings else 0
            )
            
        except Exception as e:
            self.logger.error(f"Sentence-transformers batch embedding failed: {e}")
            return EmbeddingResult(
                success=False,
                error=f"Sentence-transformers batch embedding failed: {str(e)}"
            )
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the embedding model.
        
        Returns:
            Dictionary with model information
        """
        return {
            "provider": "sentence-transformers",
            "model_name": self.model_name,
            "model_path": self.model_path,
            "dimensions": self.dimensions,
            "device": self.device,
            "batch_size": self.batch_size
        }
